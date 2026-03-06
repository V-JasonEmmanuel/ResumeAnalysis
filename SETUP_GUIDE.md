# Zensarr Project - Setup & Run Instructions

## ✅ Project Status
All code has been fixed and configured for seamless frontend-backend integration.

## 🔧 Critical Fixes Applied
1. **Backend API Port**: Fixed to use port 5001 (configured in .env as FLASK_PORT=5001)
2. **Database URI**: Updated NEO4J_URI to use `bolt://` protocol (required by neo4j driver)
3. **Frontend-Backend Proxy**: Vite configured to proxy /api requests to http://127.0.0.1:5001
4. **Error Handling**: Added graceful fallbacks for RAG manager, validator, and skill extraction
5. **API Validation**: Fixed null reference issues in process-standalone endpoint
6. **Environment Variables**: Set up proper .env configuration for both frontend and backend

## 🚀 How to Run

### Option 1: Using the startup script (Recommended)
```powershell
cd C:\Users\jason\OneDrive\Desktop\Zensarr
.\run-simple.ps1
```
This opens two new windows:
- Backend API on http://127.0.0.1:5001
- Frontend on http://localhost:3000

### Option 2: Manual startup

#### Terminal 1 - Backend API:
```powershell
cd C:\Users\jason\OneDrive\Desktop\Zensarr\backend
python api.py
```
Expected output: `* Running on http://127.0.0.1:5001`

#### Terminal 2 - Frontend:
```powershell
cd C:\Users\jason\OneDrive\Desktop\Zensarr\frontend
npm run dev
```
Expected output: `Local: http://localhost:3000`

### Then:
Open your browser to **http://localhost:3000**

## 📋 Architecture

### Backend (Flask API on port 5001)
- **api.py**: Main Flask application with all REST endpoints
- **neo4j_connector.py**: Neo4j database connection management
- **skill_validator.py**: Skill extraction and validation
- **rag_manager.py**: RAG (Retrieval-Augmented Generation) operations
- **.env**: Configuration (FLASK_PORT=5001, NEO4J_URI, API keys)

### Frontend (React + Vite on port 3000)
- **vite.config.js**: Configured to proxy /api calls to backend:5001
- **.env**: (empty) - Uses relative API paths via Vite proxy
- **src/hooks/useNeo4jData.js**: Custom hook for API data fetching
- **src/components/**: React components for visualization

## 🔌 API Connectivity

All frontend API calls are made to relative paths like `/api/graph/{id}`:
```javascript
// Frontend automatically proxies these to backend via Vite
GET  /api/graph/<resume_id>
GET  /api/metrics/<resume_id>  
POST /api/upload
POST /api/process-standalone
etc...
```

The Vite dev server proxy (port 3000) forwards to Flask API (port 5001).

## 🧪 Testing Connectivity

Once both are running, test the connection:

### Via curl:
```powershell
# Test backend directly
curl http://127.0.0.1:5001/api/health

# Test frontend proxy
curl http://localhost:3000/api/health
```

Both should return: `{"status": "healthy", ...}`

## ⚙️ Configuration Files

### Root: .env
```
FLASK_PORT=5001
NEO4J_URI=bolt://127.0.0.1:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=Jason@2005
HUGGINGFACE_TOKEN=hf_...
OPENAI_API_KEY=sk-...
```

### Frontend: frontend/.env
```
VITE_API_BASE_URL=  # Empty - uses Vite proxy
```

### Frontend: frontend/vite.config.js
```javascript
proxy: {
    '/api': {
        target: 'http://127.0.0.1:5001',
        changeOrigin: true,
    }
}
```

## 📝 Key Features
- **T-Shape Skill Visualization**: Graph-based skill analysis
- **Resume Processing**: PDF upload and parsing
- **AI Integration**: OpenAI RAG for job matching
- **Interview Questions**: Auto-generated based on profile
- **Team Analysis**: Multi-resume comparison
- **Neo4j Graph Database**: Skill relationship storage

## ❌ Troubleshooting

### Backend won't start
- Check Python 3.9+ installed: `python --version`
- Check virtual environment: `.\venv\Scripts\activate`
- Install dependencies: `pip install -r requirements.txt`

### Frontend build issues
- Check Node installed: `npm --version`
- Install modules: `npm install`
- Clear cache: `npm cache clean --force`

### API connection errors
- Verify backend running: `curl http://127.0.0.1:5001/api/health`
- Check proxy in vite.config.js is set to port 5001
- Ensure .env FLASK_PORT=5001

### Neo4j database connection
- Default: bolt://127.0.0.1:7687 (local Neo4j)
- Update .env if using different instance
- Backend gracefully handles offline mode

## 📚 Documentation
See INTEGRATION.md for detailed integration guide.

---
**Ready to use!** Both frontend and backend are fully connected and error-handled.
