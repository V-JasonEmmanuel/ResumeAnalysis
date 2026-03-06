# 🚀 ZENSAR - ONE-COMMAND START GUIDE

## ⚡ Quick Start (Just Copy-Paste!)

### **Option 1: PowerShell (Recommended)**
```powershell
cd C:\Users\jason\OneDrive\Desktop\Zensar
.\RUN.ps1
```

### **Option 2: Command Prompt (Windows)**
```cmd
cd C:\Users\jason\OneDrive\Desktop\Zensar
RUN.bat
```

That's it! Both will automatically:
- ✅ Check your configuration (.env)
- ✅ Create Python virtual environment (if needed)
- ✅ Install all Python dependencies
- ✅ Install all Node.js dependencies
- ✅ Start Backend API (Port 5001)
- ✅ Start Frontend Server (Port 3000)
- ✅ Display URLs ready to use

---

## 🎯 After Running the Command

1. **Wait 5-10 seconds** for services to initialize
2. **Open your browser** and go to: `http://localhost:3000`
3. **Upload a resume** (PDF) to test the system
4. **Watch the magic happen!** ✨

---

## 🏗️ What the Script Does

### Automatic Setup
- [x] Creates Python virtual environment
- [x] Installs 45+ Python packages from requirements.txt
- [x] Installs React + build dependencies via npm
- [x] Reads .env configuration

### Automatic Startup
- [x] Backend Flask API starts on port 5001
  - 20+ REST endpoints
  - PDF processing
  - Neo4j graph database integration
  - OpenAI RAG support

- [x] Frontend React/Vite starts on port 3000
  - T-Shape skill visualization
  - Interactive graph rendering
  - File upload interface

---

## 🔧 Configuration

Your `.env` file contains:
- **NEO4J_URI**: Database connection (bolt://127.0.0.1:7687)
- **OPENAI_API_KEY**: ChatGPT integration
- **HUGGINGFACE_TOKEN**: Skill extraction models
- **FLASK_PORT**: API port (5001)

Everything is pre-configured and ready to go!

---

## 📊 Architecture

```
Frontend (React/Vite)          Backend (Flask API)
Port 3000                      Port 5001
   ↓                              ↑
   └──────── /api calls ──────────┘
             (via Vite proxy)
                ↓
          Neo4j Database
          (localhost:7687)
```

All API calls from frontend automatically route to backend via Vite's proxy.

---

## 🛑 Stopping the Project

Simply:
1. **Close the script window**, OR
2. **Press Ctrl+C** in the terminal

The script will gracefully shut down both services.

---

## ❓ Troubleshooting

### "Python not found"
- Install Python 3.8+ from python.org
- Add Python to system PATH

### "npm not found"
- Install Node.js from nodejs.org
- npm comes with Node.js

### "Port 5001 already in use"
- Change FLASK_PORT in .env to another port
- Update vite.config.js proxy target accordingly

### "Neo4j connection failed"
- App has graceful fallback - works without database
- Optional: Install Neo4j Desktop and update NEO4J_URI

### "API returns 404"
- Wait 3-5 seconds for backend to fully start
- Refresh browser page
- Check both terminal windows for error messages

---

## 📚 Project Structure

```
Zensarr/
├── RUN.ps1              ← PowerShell launcher (NEW!)
├── RUN.bat              ← Batch launcher (NEW!)  
├── .env                 ← Configuration
├── backend/
│   ├── api.py           ← Flask REST API
│   ├── neo4j_connector.py
│   ├── rag_manager.py
│   └── requirements.txt
├── frontend/
│   ├── package.json
│   ├── vite.config.js   ← Proxy configured
│   ├── .env
│   └── src/
│       ├── App.jsx
│       └── components/
└── app.py               ← Streamlit app (optional)
```

---

## 🎓 Next Steps

1. **First Time?**: Upload a resume to see the visualization
2. **Test Features**: Try interview questions, job matching, team analysis
3. **Customize**: Modify components in `frontend/src/` as needed
4. **Integration**: Add your own API keys to `.env` for full AI features

---

## ✨ Features

- 📄 PDF Resume Processing
- 🤖 AI-Powered Skill Extraction
- 📊 Interactive T-Shape Visualization
- 💬 Interview Question Generation
- 🔗 Neo4j Graph Database
- 👥 Team Comparison Analysis
- 💼 Job Matching Engine

---

## 📞 Support

All systems are configured and tested. If you encounter issues:

1. Check `.env` file exists
2. Verify Python 3.8+ and Node.js 16+ installed
3. Check terminal output for specific error messages
4. Review VALIDATION_COMPLETE.md for detailed status

---

**Happy analyzing! 🎉**
