# Integration Guide: React Frontend + Streamlit Backend

This guide explains how the React visualization frontend integrates with your existing Streamlit-based T-Shape Skill Analysis System.

## Architecture Overview

### Dual Frontend Approach

The system uses a **dual frontend architecture**:

1. **Streamlit App** (`app.py`): Data processing, resume upload, admin interface
2. **React App** (this project): Production-grade visualizations, presentations

Both frontends connect to the **same Neo4j database** through a **shared Flask API**.

```
┌─────────────────┐
│  Streamlit App  │ ← Data Processing, Admin
└────────┬────────┘
         │
         ├─────────────────┐
         │                 │
         ▼                 ▼
    ┌────────┐        ┌────────┐
    │ Neo4j  │◄───────┤ Flask  │
    │Database│        │  API   │
    └────────┘        └───┬────┘
                          │
                          ▼
                  ┌───────────────┐
                  │  React Frontend│ ← Visualization
                  └───────────────┘
```

## Why This Architecture?

### Streamlit Strengths
- ✅ Rapid prototyping
- ✅ Easy data processing pipelines
- ✅ Built-in file upload
- ✅ Quick admin interfaces

### Streamlit Limitations
- ❌ Limited D3.js integration
- ❌ Less control over animations
- ❌ Harder to customize UI
- ❌ Not ideal for production presentations

### React Strengths
- ✅ Full D3.js control
- ✅ Smooth animations
- ✅ Professional UI/UX
- ✅ Production-ready
- ✅ Conference-quality visualizations

## Integration Steps

### 1. Shared Neo4j Database

Both applications use the **same Neo4j instance**:

**Streamlit** (`app.py`):
```python
driver = GraphDatabase.driver(
    "bolt://localhost:7687",
    auth=("neo4j", "password")
)
```

**Flask API** (`backend/api.py`):
```python
connector = Neo4jConnector(
    uri="bolt://localhost:7687",
    user="neo4j",
    password="password"
)
```

**React** (via Flask API):
```javascript
const response = await axios.get('http://localhost:5000/api/graph/resume_id');
```

### 2. Data Flow

#### Resume Upload Flow (Streamlit)
```
User uploads PDF → Streamlit processes → 
Extracts skills → Stores in Neo4j → 
React can now visualize
```

#### Visualization Flow (React)
```
User selects resume → React fetches from API → 
API queries Neo4j → Returns graph data → 
React renders D3 visualization
```

### 3. Running Both Applications

#### Option A: Sequential Workflow
1. Use Streamlit for data processing
2. Switch to React for visualization

```bash
# Step 1: Process resumes with Streamlit
streamlit run app.py

# Step 2: Visualize with React
cd frontend && npm run dev
```

#### Option B: Parallel Workflow
Run both simultaneously on different ports:

```bash
# Terminal 1: Streamlit (port 8501)
streamlit run app.py

# Terminal 2: Flask API (port 5000)
cd backend && python api.py

# Terminal 3: React (port 3000)
cd frontend && npm run dev
```

### 4. Port Configuration

| Service | Port | URL |
|---------|------|-----|
| Streamlit | 8501 | http://localhost:8501 |
| Flask API | 5000 | http://localhost:5000 |
| React | 3000 | http://localhost:3000 |
| Neo4j | 7687 | bolt://localhost:7687 |
| Neo4j Browser | 7474 | http://localhost:7474 |

## Sharing Data Between Frontends

### Scenario 1: Process in Streamlit, Visualize in React

1. Upload resume in Streamlit
2. Streamlit extracts skills and stores in Neo4j
3. React fetches the same data via Flask API
4. React renders interactive visualization

### Scenario 2: Hybrid Workflow

1. Use Streamlit for:
   - Resume upload
   - Skill extraction
   - Data validation
   - Admin tasks

2. Use React for:
   - Client presentations
   - Interactive demos
   - Conference talks
   - Production deployments

## Migrating Existing Streamlit Visualizations

If you have existing Streamlit visualizations you want to migrate:

### Before (Streamlit):
```python
import streamlit as st
import plotly.graph_objects as go

fig = go.Figure(...)
st.plotly_chart(fig)
```

### After (React + D3):
```javascript
import * as d3 from 'd3';

const svg = d3.select(svgRef.current);
// Full D3 control
```

### Migration Checklist

- [ ] Identify Streamlit visualizations to migrate
- [ ] Extract data queries from Streamlit
- [ ] Add corresponding Flask API endpoints
- [ ] Implement D3 visualization in React
- [ ] Test data consistency
- [ ] Compare visual output

## Deployment Strategies

### Strategy 1: Separate Deployments

**Streamlit** (Internal):
- Deploy on internal server
- Used by team for data processing
- Not public-facing

**React** (Public):
- Deploy on production server
- Used for client demos
- Public-facing

### Strategy 2: Unified Deployment

Use Docker Compose to run all services:

```yaml
version: '3.8'
services:
  neo4j:
    image: neo4j:5
    ports:
      - "7687:7687"
      - "7474:7474"
  
  flask-api:
    build: ./backend
    ports:
      - "5000:5000"
    depends_on:
      - neo4j
  
  react-frontend:
    build: ./frontend
    ports:
      - "3000:3000"
    depends_on:
      - flask-api
  
  streamlit:
    build: ./streamlit
    ports:
      - "8501:8501"
    depends_on:
      - neo4j
```

## Maintaining Consistency

### Schema Synchronization

Ensure both Streamlit and React expect the same Neo4j schema:

**Streamlit** creates:
```cypher
CREATE (s:Skill {
  name: "Python",
  domain: "Programming",
  confidence_score: 0.95,
  detection_method: "hybrid_rag"
})
```

**React** expects:
```javascript
{
  id: "skill_123",
  label: "Python",
  domain: "Programming",
  confidence: 0.95,
  detectionMethod: "hybrid_rag"
}
```

**Flask API** transforms:
```python
{
    "id": elementId(s),
    "label": s.name,
    "domain": s.domain,
    "confidence": s.confidence_score,
    "detectionMethod": s.detection_method
}
```

### Version Control

Keep schema versions in sync:

```python
# Streamlit app.py
SCHEMA_VERSION = "1.0.0"

# Flask api.py
SCHEMA_VERSION = "1.0.0"

# React constants.js
export const SCHEMA_VERSION = "1.0.0";
```

## Troubleshooting Integration Issues

### Issue: Data in Streamlit but not in React

**Cause**: Flask API not querying correctly

**Solution**:
```bash
# Test Neo4j directly
cypher-shell -u neo4j -p password
MATCH (r:Resume) RETURN r LIMIT 1;

# Test Flask API
curl http://localhost:5000/api/resumes
```

### Issue: Schema Mismatch

**Cause**: Streamlit and React expect different data structures

**Solution**:
1. Check Streamlit's Neo4j write queries
2. Check Flask API's transformation logic
3. Ensure property names match

### Issue: Port Conflicts

**Cause**: Services trying to use same port

**Solution**:
```bash
# Check what's using ports
netstat -ano | findstr :5000
netstat -ano | findstr :3000
netstat -ano | findstr :8501

# Kill processes or change ports in config
```

## Best Practices

1. **Single Source of Truth**: Neo4j is the single source of truth
2. **API Layer**: Always access Neo4j through Flask API (don't bypass)
3. **Schema Validation**: Validate data on write (Streamlit) and read (React)
4. **Error Handling**: Both frontends should handle missing data gracefully
5. **Logging**: Log all data transformations for debugging

## Future Enhancements

### Potential Integrations

1. **Real-time Updates**: Use WebSockets to push Neo4j changes to React
2. **Unified Auth**: Share authentication between Streamlit and React
3. **Shared Components**: Extract common logic into Python/JS libraries
4. **Data Sync**: Automated schema migration tools

### Migration Path

If you want to eventually replace Streamlit:

1. **Phase 1**: Keep Streamlit for data processing (current)
2. **Phase 2**: Add React admin panel
3. **Phase 3**: Migrate all Streamlit features to React
4. **Phase 4**: Deprecate Streamlit (optional)

## Summary

The React frontend **complements** your Streamlit app by providing:
- Professional visualizations
- Better animation control
- Production-ready UI
- Conference-quality demos

Both applications work together through a shared Neo4j database and Flask API, giving you the best of both worlds.
