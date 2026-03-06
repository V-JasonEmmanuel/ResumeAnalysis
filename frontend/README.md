# T-Shape Skill Visualization Frontend

A production-ready React + D3.js visualization layer for Graph-Native T-Shaped Skill Analysis. This application provides interactive, conference-quality visualizations of professional skill profiles extracted from resumes using Neo4j graph database.

## 🎯 Features

- **Interactive Force-Directed Graph**: D3.js-powered visualization with natural node positioning
- **Domain Clustering**: Convex hull boundaries showing skill domain groupings
- **T-Shape Animations**: 
  - Depth animation (vertical specialization)
  - Breadth animation (horizontal knowledge)
  - Shape comparison (T vs I vs Π vs Dash)
- **Explainable AI Tooltips**: Rich skill information with confidence scores, evidence, and graph metrics
- **Zoom & Pan**: Smooth navigation for exploring large skill graphs
- **Real-time Metrics**: Live T-shape classification and scoring
- **Responsive Design**: Works on desktop and tablet devices

## 📋 Prerequisites

- **Node.js**: v18+ (for React and Vite)
- **Python**: 3.9+ (for Flask API)
- **Neo4j**: 5.x (graph database)
- **npm** or **yarn**: Package manager

## 🚀 Quick Start

### 1. Backend Setup (Flask API)

```bash
# Navigate to backend directory
cd backend

# Create virtual environment
python -m venv venv

# Activate virtual environment
# Windows:
venv\Scripts\activate
# macOS/Linux:
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Create .env file
copy .env.example .env

# Edit .env with your Neo4j credentials
# NEO4J_URI=bolt://localhost:7687
# NEO4J_USER=neo4j
# NEO4J_PASSWORD=your_password

# Start Flask API
python api.py
```

The API will start on `http://localhost:5000`

### 2. Frontend Setup (React)

```bash
# Navigate to frontend directory
cd frontend

# Install dependencies
npm install

# Create .env file
copy .env.example .env

# Start development server
npm run dev
```

The React app will start on `http://localhost:3000`

### 3. Access the Application

Open your browser and navigate to `http://localhost:3000`

## 📁 Project Structure

```
Zensarr/
├── backend/
│   ├── api.py                 # Flask RESTful API
│   ├── neo4j_connector.py     # Neo4j database connector
│   ├── requirements.txt       # Python dependencies
│   └── .env.example           # Environment template
│
└── frontend/
    ├── src/
    │   ├── components/
    │   │   ├── TShapeCanvas.jsx       # Main D3 visualization
    │   │   ├── TooltipCard.jsx        # Explainable AI tooltip
    │   │   ├── AnimationControls.jsx  # Animation triggers
    │   │   ├── ResumeSelector.jsx     # Resume dropdown
    │   │   ├── MetricsOverlay.jsx     # T-shape metrics
    │   │   ├── LoadingState.jsx       # Loading spinner
    │   │   └── ErrorState.jsx         # Error display
    │   │
    │   ├── hooks/
    │   │   ├── useNeo4jData.js        # API data fetching
    │   │   ├── useGraphLayout.js      # D3 force simulation
    │   │   ├── useTooltip.js          # Tooltip management
    │   │   └── useAnimation.js        # Animation orchestration
    │   │
    │   ├── utils/
    │   │   ├── animationSequences.js  # T-shape animations
    │   │   ├── graphTransforms.js     # Data processing
    │   │   └── colorUtils.js          # Visual encoding
    │   │
    │   ├── App.jsx                    # Main application
    │   ├── App.css                    # App styles
    │   ├── index.css                  # Global styles
    │   └── main.jsx                   # React entry point
    │
    ├── package.json
    ├── vite.config.js
    └── .env.example
```

## 🔌 API Endpoints

### GET `/api/health`
Health check for API and database connectivity

### GET `/api/resumes`
List all available resumes
```json
[
  {
    "id": "4:abc123",
    "name": "john_doe_resume.pdf",
    "uploadDate": "2024-01-15T10:30:00",
    "candidateName": "John Doe"
  }
]
```

### GET `/api/graph/<resume_id>`
Get complete T-shape graph data
- Query params: `confidence_threshold` (optional, 0-1)

### GET `/api/metrics/<resume_id>`
Get T-shape metrics (depth, breadth, classification)

### GET `/api/skill/<skill_id>`
Get detailed skill information

## 🎨 Customization

### Adjusting Force Simulation

Edit `frontend/src/hooks/useGraphLayout.js`:

```javascript
const { layoutNodes, layoutEdges } = useGraphLayout(
  nodes,
  edges,
  dimensions,
  {
    linkDistance: 100,        // Distance between connected nodes
    linkStrength: 0.5,        // Strength of link force
    chargeStrength: -300,     // Node repulsion strength
    collideRadius: 30,        // Collision detection radius
    domainClusterStrength: 0.3 // Domain clustering strength
  }
);
```

### Changing Color Palette

Edit `frontend/src/utils/colorUtils.js`:

```javascript
export const DOMAIN_COLORS = {
  'Programming': '#3b82f6',
  'Data Science': '#10b981',
  // Add your custom domain colors
};
```

### Animation Duration

Adjust in `frontend/src/components/AnimationControls.jsx`:

```javascript
const [duration, setDuration] = useState(3000); // milliseconds
```

## 🐛 Troubleshooting

### API Connection Failed

**Problem**: React app can't connect to Flask API

**Solution**:
1. Verify Flask is running on port 5000: `curl http://localhost:5000/api/health`
2. Check CORS settings in `backend/api.py`
3. Ensure `.env` has correct `VITE_API_BASE_URL`

### Neo4j Connection Error

**Problem**: "Failed to connect to Neo4j"

**Solution**:
1. Verify Neo4j is running: `neo4j status`
2. Check credentials in `backend/.env`
3. Test connection: `python -c "from neo4j_connector import get_connector; get_connector()"`

### No Resumes Showing

**Problem**: Resume dropdown is empty

**Solution**:
1. Verify data exists in Neo4j: `MATCH (r:Resume) RETURN count(r)`
2. Check Flask logs for errors
3. Ensure Neo4j schema matches expected structure

### Graph Not Rendering

**Problem**: Blank visualization canvas

**Solution**:
1. Open browser console for errors
2. Verify data structure matches expected schema
3. Check that nodes have `x`, `y`, `domain` properties
4. Ensure D3.js is loaded correctly

### Slow Performance

**Problem**: Laggy animations or interactions

**Solution**:
1. Reduce number of nodes with confidence threshold
2. Adjust force simulation parameters
3. Disable animations during interaction
4. Use production build: `npm run build`

## 🏗️ Building for Production

```bash
# Frontend
cd frontend
npm run build

# Output will be in frontend/dist/
# Serve with nginx, Apache, or any static file server

# Backend
cd backend
gunicorn -w 4 -b 0.0.0.0:5000 api:app
```

## 🧪 Development Tips

### Hot Reload

Both frontend and backend support hot reload:
- React: Vite automatically reloads on file changes
- Flask: Set `FLASK_DEBUG=True` in `.env`

### Debugging

**Frontend**:
```javascript
// Add to components for debugging
console.log('Node data:', nodes);
```

**Backend**:
```python
# Flask logs automatically print to console
logger.info(f"Processing resume {resume_id}")
```

### Testing API Endpoints

```bash
# Health check
curl http://localhost:5000/api/health

# Get resumes
curl http://localhost:5000/api/resumes

# Get graph data
curl http://localhost:5000/api/graph/4:abc123

# Get metrics
curl http://localhost:5000/api/metrics/4:abc123
```

## 📊 Neo4j Schema Requirements

The application expects the following Neo4j schema:

```cypher
// Resume node
(:Resume {
  filename: String,
  upload_date: DateTime,
  candidate_name: String
})

// Skill node
(:Skill {
  name: String,
  domain: String,
  confidence_score: Float,
  detection_method: String,
  evidence_text: [String],
  betweenness_centrality: Float,
  clustering_coefficient: Float,
  pagerank_score: Float,
  role_relevance_score: Float
})

// Relationships
(:Resume)-[:HAS_SKILL]->(:Skill)
(:Skill)-[:SIMILAR_TO {similarity_score: Float}]->(:Skill)
```

## 🤝 Contributing

This is a production-ready system. To extend functionality:

1. **Add new animation**: Create function in `animationSequences.js`
2. **Add new metric**: Update `neo4j_connector.py` and `MetricsOverlay.jsx`
3. **Add new visualization**: Create component in `components/`
4. **Add new API endpoint**: Update `api.py` and `useNeo4jData.js`

## 📝 License

MIT License - feel free to use in your projects

## 🙏 Acknowledgments

- **D3.js**: Powerful visualization library
- **React**: UI framework
- **Neo4j**: Graph database
- **Vite**: Fast build tool
- **Flask**: Python web framework

## 📧 Support

For issues or questions:
1. Check troubleshooting section above
2. Review browser console for errors
3. Check Flask API logs
4. Verify Neo4j connection and data

---

**Built with ❤️ for research-grade skill analysis**
