"""
Flask RESTful API for T-Shape Skill Visualization
Exposes Neo4j graph data to React frontend with proper data transformation.
"""

from flask import Flask, jsonify, request
from flask_cors import CORS
from dotenv import load_dotenv
from werkzeug.utils import secure_filename
import os
import logging
from typing import Dict, Any, List, Optional, Tuple
from collections import Counter, defaultdict
from datetime import datetime
import json
import uuid
import re
import urllib.request
import PyPDF2
import numpy as np

# Configure logging first
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Defer neo4j imports to avoid slow startup (neo4j pulls in pandas/numpy)
Neo4jDateTime = None

from flask.json.provider import DefaultJSONProvider

# Lazy neo4j connector - only load when first needed
_connector_instance = None
_connector_module = None

def get_connector():
    global _connector_instance, _connector_module, Neo4jDateTime
    if _connector_module is None:
        try:
            from neo4j_connector import get_connector as _get, close_connector as _close
            _connector_module = (_get, _close)
            try:
                from neo4j.time import DateTime as Neo4jDateTime
            except ImportError:
                pass
        except Exception as e:
            logger.warning(f"Neo4j connector not available: {e}")
            _connector_module = (lambda: None, lambda: None)
    return _connector_module[0]()

def close_connector():
    global _connector_module
    if _connector_module and _connector_module[1]:
        _connector_module[1]()

# Lazy imports - only load heavy ML deps when actually needed (avoids slow startup)
_validator_module = None
_rag_manager_module = None
_rag_flow_module = None
_langchain_neo4j = None
_rag_pipeline_module = None
_rag_skill_extractor_module = None

def get_validator():
    global _validator_module
    if _validator_module is None:
        try:
            from skill_validator import get_validator as _get
            _validator_module = _get
        except Exception as e:
            logger.warning(f"Skill validator not available: {e}")
            raise RuntimeError("Skill validator not available")
    return _validator_module()

def get_rag_manager():
    global _rag_manager_module
    if _rag_manager_module is None:
        try:
            from rag_manager import get_rag_manager as _get
            _rag_manager_module = _get
        except Exception as e:
            logger.warning(f"RAG manager not available: {e}")
            raise RuntimeError("RAG manager not available")
    return _rag_manager_module()

def get_rag_flow():
    global _rag_flow_module
    if _rag_flow_module is None:
        try:
            from rag_flow import get_rag_flow as _get
            _rag_flow_module = _get
        except Exception as e:
            logger.warning(f"RAG flow not available: {e}")
            raise RuntimeError("RAG flow not available")
    return _rag_flow_module()

def get_rag_pipeline():
    """Lazy-load the hallucination-safe RAG pipeline."""
    global _rag_pipeline_module
    if _rag_pipeline_module is None:
        try:
            from rag_pipeline import get_rag_pipeline as _get
            _rag_pipeline_module = _get
        except Exception as e:
            logger.warning(f"RAG pipeline not available: {e}")
            raise RuntimeError("RAG pipeline not available")
    return _rag_pipeline_module()

def get_rag_skill_extractor():
    """Lazy-load the RAG-grounded skill extractor."""
    global _rag_skill_extractor_module
    if _rag_skill_extractor_module is None:
        try:
            from rag_skill_extractor import get_skill_extractor as _get
            _rag_skill_extractor_module = _get
        except Exception as e:
            logger.warning(f"RAG skill extractor not available: {e}")
            raise RuntimeError("RAG skill extractor not available")
    return _rag_skill_extractor_module()

def _get_langchain_neo4j():
    global _langchain_neo4j
    if _langchain_neo4j is None:
        try:
            from langchain_neo4j import Neo4jVector
            from langchain_openai import OpenAIEmbeddings, ChatOpenAI
            _langchain_neo4j = (Neo4jVector, OpenAIEmbeddings, ChatOpenAI)
        except ImportError as e:
            logger.warning(f"LangChain Neo4j not available: {e}")
            _langchain_neo4j = (None, None, None)
    return _langchain_neo4j

Neo4jVector = None  # Set on first use
OpenAIEmbeddings = None
ChatOpenAI = None

# ---------------------------------------------------------------------------
# Skill archetypes & team specialization metadata
# ---------------------------------------------------------------------------
ROLE_PROFILES = {
    "AI Engineer": {
        "core": ["machine learning", "deep learning", "pytorch", "tensorflow", "python"],
        "support": ["mlops", "feature engineering", "vector search", "rag", "llm"]
    },
    "Data Scientist": {
        "core": ["data science", "statistics", "sql", "python", "pandas"],
        "support": ["visualization", "experiment design", "a/b testing", "forecasting"]
    },
    "Backend Developer": {
        "core": ["python", "api development", "rest", "databases", "microservices"],
        "support": ["docker", "kubernetes", "event driven", "testing"]
    },
    "Full-Stack Developer": {
        "core": ["react", "javascript", "api development", "node.js", "typescript"],
        "support": ["ui/ux", "testing", "design systems", "css"]
    },
    "DevOps Engineer": {
        "core": ["devops", "ci/cd", "kubernetes", "terraform", "cloud"],
        "support": ["observability", "sre", "platform engineering"]
    },
    "Cloud Engineer": {
        "core": ["aws", "azure", "gcp", "infrastructure", "networking"],
        "support": ["automation", "security", "cost optimization"]
    }
}

TEAM_SPECIALIZATIONS = {
    "Applied AI Pod": {
        "roles": {"AI Engineer", "Data Scientist"},
        "description": "Focuses on AI-first features, model deployment, and experimentation."
    },
    "Platform Guild": {
        "roles": {"Backend Developer", "DevOps Engineer", "Cloud Engineer"},
        "description": "Owns APIs, reliability, and platform automation." 
    },
    "Product Experience": {
        "roles": {"Full-Stack Developer", "Backend Developer"},
        "description": "Delivers end-user features and cross-functional integrations."
    },
    "Generalist Guild": {
        "roles": set(),
        "description": "Versatile team with mixed capabilities."
    }
}

def _normalize_skill_name(name: str) -> str:
    slug = re.sub(r"[^a-z0-9+# ]+", " ", (name or "").lower())
    return re.sub(r"\s+", " ", slug).strip()

def _score_role_fit(skills: List[Dict[str, Any]], profile: Dict[str, List[str]]) -> Tuple[float, List[str]]:
    if not skills:
        return 0.0, profile.get("core", [])
    observed = {_normalize_skill_name(s['name']) for s in skills}
    core = [ _normalize_skill_name(s) for s in profile.get('core', []) ]
    matches = [skill for skill in core if skill in observed]
    missing = [orig for orig, norm in zip(profile.get('core', []), core) if norm not in observed]
    coverage = len(matches) / max(len(core), 1)
    return coverage, missing

def _summarize_shape_profile(skills: List[Dict[str, Any]]) -> Dict[str, Any]:
    if not skills:
        return {
            "classification": "Unknown",
            "breadth": 0,
            "depth": 0.0,
            "topSkills": [],
            "bestRole": "Generalist",
            "roleConfidence": 0.0,
            "missingSkills": [],
            "specialization": "Generalist Guild",
            "confidence": 0.0,
            "shapeVector": {"depth": 0.0, "breadth": 0},
            "resumeScore": 0.0,
            "dominantDomains": []
        }

    domain_counts = Counter((skill.get('domain') or 'General').title() for skill in skills)
    breadth = len(domain_counts)
    top_confidences = sorted((float(skill.get('confidence', 0.0)) for skill in skills), reverse=True)
    depth = top_confidences[0] if top_confidences else 0.0
    secondary = top_confidences[1] if len(top_confidences) > 1 else 0.0

    classification = "I-shaped"
    if breadth >= 2 and depth >= 0.65:
        classification = "T-shaped"
    if breadth >= 3 and secondary >= 0.6:
        classification = "Pi-shaped"
    if breadth == 0:
        classification = "Unknown"

    skill_sorted = sorted(skills, key=lambda s: s.get('confidence', 0), reverse=True)
    top_skills = [
        {
            "name": skill['name'],
            "confidence": float(round(skill.get('confidence', 0), 3)),
            "domain": skill.get('domain', 'General')
        }
        for skill in skill_sorted[:6]
    ]

    best_role = "Generalist"
    best_score = 0.0
    missing_skills = []
    for role, profile in ROLE_PROFILES.items():
        score, missing = _score_role_fit(skills, profile)
        if score > best_score:
            best_role = role
            best_score = score
            missing_skills = missing

    specialization = "Generalist Guild"
    for team_name, metadata in TEAM_SPECIALIZATIONS.items():
        if not metadata['roles'] or best_role in metadata['roles']:
            specialization = team_name
            break

    breadth_norm = min(breadth / 6, 1.0)
    depth_norm = min(depth, 1.0)
    skills_norm = min(len(skills) / 35, 1.0)
    resume_score = round(depth_norm * 45 + breadth_norm * 35 + skills_norm * 20, 1)

    return {
        "classification": classification,
        "breadth": breadth,
        "depth": round(depth, 3),
        "topSkills": top_skills,
        "bestRole": best_role,
        "roleConfidence": round(best_score, 3),
        "missingSkills": missing_skills[:6],
        "specialization": specialization,
        "confidence": round(min(1.0, depth_norm + breadth_norm * 0.25), 3),
        "shapeVector": {"depth": round(depth, 3), "breadth": breadth},
        "resumeScore": resume_score,
        "dominantDomains": [domain for domain, _ in domain_counts.most_common(4)]
    }

def _aggregate_team_insights(teammates: List[Dict[str, Any]]) -> Dict[str, Any]:
    if not teammates:
        return {
            "shapeHistogram": {},
            "specializationHistogram": {},
            "dominantSpecialization": "Generalist Guild",
            "teamTypeDescription": TEAM_SPECIALIZATIONS["Generalist Guild"]["description"],
            "missingSkills": []
        }

    shape_hist = Counter(t.get('shape', 'Unknown') for t in teammates)
    specialization_hist = Counter(t.get('specialization', 'Generalist Guild') for t in teammates)
    dominant_specialization = specialization_hist.most_common(1)[0][0]
    missing = sorted({skill for tm in teammates for skill in tm.get('missingSkills', [])})

    return {
        "shapeHistogram": dict(shape_hist),
        "specializationHistogram": dict(specialization_hist),
        "dominantSpecialization": dominant_specialization,
        "teamTypeDescription": TEAM_SPECIALIZATIONS.get(dominant_specialization, TEAM_SPECIALIZATIONS["Generalist Guild"]).get("description"),
        "missingSkills": missing[:10]
    }

class CustomJSONProvider(DefaultJSONProvider):
    def default(self, obj):
        if Neo4jDateTime and isinstance(obj, Neo4jDateTime):
            return str(obj)
        if isinstance(obj, datetime):
            return obj.isoformat()
        if isinstance(obj, np.integer):
            return int(obj)
        if isinstance(obj, np.floating):
            return float(obj)
        if isinstance(obj, np.ndarray):
            return obj.tolist()
        return super().default(obj)

# Load environment variables from .env file
load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

# Initialize Flask application
app = Flask(__name__)
app.json = CustomJSONProvider(app)

# Configure file uploads
UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), 'uploads')
ALLOWED_EXTENSIONS = {'pdf', 'json'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size

# Create upload folder if it doesn't exist
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# Configure CORS for local development - Permissive for debugging
CORS(app, resources={r"/api/*": {"origins": "*"}})

def allowed_file(filename):
    """Check if file extension is allowed."""
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def extract_text_from_pdf(pdf_path: str) -> str:
    """Extract text content from PDF file."""
    text = ""
    try:
        with open(pdf_path, 'rb') as file:
            pdf_reader = PyPDF2.PdfReader(file)
            for page in pdf_reader.pages:
                text += page.extract_text() + "\n"
    except Exception as e:
        logger.error(f"Error extracting text from PDF: {str(e)}")
        raise
    return text

def _fallback_skill_extraction(resume_text: str) -> List[Dict[str, Any]]:
    """
    Fallback skill extraction using comprehensive keyword matching
    with the RAG skill extractor's canonical taxonomy for proper domain assignment.
    """
    text_lower = resume_text.lower()
    skills = []
    seen = set()  # track canonical names to avoid duplicates

    # Use comprehensive SKILL_CANONICAL from rag_skill_extractor if available
    try:
        from rag_skill_extractor import SKILL_CANONICAL
        canonical_map = SKILL_CANONICAL
    except Exception:
        # Inline fallback with comprehensive mappings
        canonical_map = {
            # Programming
            'python': ('Python', 'Programming'), 'java': ('Java', 'Programming'),
            'javascript': ('JavaScript', 'Programming'), 'typescript': ('TypeScript', 'Programming'),
            'c++': ('C++', 'Programming'), 'c#': ('C#', 'Programming'),
            'go': ('Go', 'Programming'), 'golang': ('Go', 'Programming'),
            'rust': ('Rust', 'Programming'), 'ruby': ('Ruby', 'Programming'),
            'php': ('PHP', 'Programming'), 'swift': ('Swift', 'Programming'),
            'kotlin': ('Kotlin', 'Programming'), 'scala': ('Scala', 'Programming'),
            'r': ('R', 'Programming'), 'matlab': ('MATLAB', 'Programming'),
            # AI / Data Science
            'machine learning': ('Machine Learning', 'Data Science'),
            'deep learning': ('Deep Learning', 'Data Science'),
            'data analysis': ('Data Analysis', 'Data Science'),
            'nlp': ('NLP', 'AI'), 'natural language processing': ('NLP', 'AI'),
            'computer vision': ('Computer Vision', 'AI'),
            'tensorflow': ('TensorFlow', 'AI'), 'pytorch': ('PyTorch', 'AI'),
            'pandas': ('Pandas', 'Data Science'), 'numpy': ('NumPy', 'Data Science'),
            'scikit-learn': ('Scikit-Learn', 'Data Science'),
            'langchain': ('LangChain', 'AI'), 'openai': ('OpenAI', 'AI'),
            'rag': ('RAG', 'AI'), 'llm': ('LLM', 'AI'),
            'generative ai': ('Generative AI', 'AI'),
            'prompt engineering': ('Prompt Engineering', 'AI'),
            'ultralytics': ('Ultralytics', 'AI'),
            # Cloud
            'aws': ('AWS', 'Cloud'), 'azure': ('Azure', 'Cloud'),
            'gcp': ('GCP', 'Cloud'), 'google cloud': ('GCP', 'Cloud'),
            'firebase': ('Firebase', 'Cloud'), 'heroku': ('Heroku', 'Cloud'),
            'digitalocean': ('DigitalOcean', 'Cloud'),
            'sagemaker': ('SageMaker', 'Cloud'), 'ec2': ('EC2', 'Cloud'),
            's3': ('S3', 'Cloud'), 'lambda': ('AWS Lambda', 'Cloud'),
            # DevOps
            'docker': ('Docker', 'DevOps'), 'kubernetes': ('Kubernetes', 'DevOps'),
            'k8s': ('Kubernetes', 'DevOps'), 'terraform': ('Terraform', 'DevOps'),
            'ci/cd': ('CI/CD', 'DevOps'), 'cicd': ('CI/CD', 'DevOps'),
            'jenkins': ('Jenkins', 'DevOps'), 'github actions': ('GitHub Actions', 'DevOps'),
            'gitlab ci': ('GitLab CI', 'DevOps'), 'ansible': ('Ansible', 'DevOps'),
            'git': ('Git', 'DevOps'), 'github': ('GitHub', 'DevOps'),
            'gitlab': ('GitLab', 'DevOps'), 'bitbucket': ('Bitbucket', 'DevOps'),
            'nginx': ('Nginx', 'DevOps'), 'linux': ('Linux', 'DevOps'),
            'prometheus': ('Prometheus', 'DevOps'), 'grafana': ('Grafana', 'DevOps'),
            # Database
            'sql': ('SQL', 'Database'), 'postgresql': ('PostgreSQL', 'Database'),
            'postgres': ('PostgreSQL', 'Database'), 'mysql': ('MySQL', 'Database'),
            'mongodb': ('MongoDB', 'Database'), 'redis': ('Redis', 'Database'),
            'neo4j': ('Neo4j', 'Database'), 'elasticsearch': ('Elasticsearch', 'Database'),
            'dynamodb': ('DynamoDB', 'Database'), 'sqlite': ('SQLite', 'Database'),
            'snowflake': ('Snowflake', 'Database'), 'cassandra': ('Cassandra', 'Database'),
            # Frontend
            'react': ('React', 'Frontend'), 'reactjs': ('React', 'Frontend'),
            'vue': ('Vue.js', 'Frontend'), 'angular': ('Angular', 'Frontend'),
            'svelte': ('Svelte', 'Frontend'), 'next.js': ('Next.js', 'Frontend'),
            'nextjs': ('Next.js', 'Frontend'), 'html': ('HTML', 'Frontend'),
            'html5': ('HTML', 'Frontend'), 'css': ('CSS', 'Frontend'),
            'css3': ('CSS', 'Frontend'), 'sass': ('SASS', 'Frontend'),
            'scss': ('SASS', 'Frontend'), 'tailwind': ('Tailwind CSS', 'Frontend'),
            'tailwindcss': ('Tailwind CSS', 'Frontend'),
            'bootstrap': ('Bootstrap', 'Frontend'), 'webpack': ('Webpack', 'Frontend'),
            'vite': ('Vite', 'Frontend'), 'jquery': ('jQuery', 'Frontend'),
            'redux': ('Redux', 'Frontend'), 'd3': ('D3.js', 'Frontend'),
            'd3.js': ('D3.js', 'Frontend'),
            # Backend
            'node.js': ('Node.js', 'Backend'), 'nodejs': ('Node.js', 'Backend'),
            'express': ('Express.js', 'Backend'), 'express.js': ('Express.js', 'Backend'),
            'django': ('Django', 'Backend'), 'flask': ('Flask', 'Backend'),
            'fastapi': ('FastAPI', 'Backend'), 'spring': ('Spring', 'Backend'),
            'spring boot': ('Spring Boot', 'Backend'),
            'rails': ('Ruby on Rails', 'Backend'), 'laravel': ('Laravel', 'Backend'),
            'graphql': ('GraphQL', 'Backend'), 'rest api': ('REST API', 'Backend'),
            'rest': ('REST API', 'Backend'), 'microservices': ('Microservices', 'Backend'),
            'kafka': ('Apache Kafka', 'Backend'), 'rabbitmq': ('RabbitMQ', 'Backend'),
            'grpc': ('gRPC', 'Backend'),
            # Testing
            'pytest': ('Pytest', 'Testing'), 'jest': ('Jest', 'Testing'),
            'selenium': ('Selenium', 'Testing'), 'cypress': ('Cypress', 'Testing'),
            'unit testing': ('Unit Testing', 'Testing'),
            # Management
            'agile': ('Agile', 'Management'), 'scrum': ('Scrum', 'Management'),
            'jira': ('Jira', 'Management'), 'confluence': ('Confluence', 'Management'),
            'leadership': ('Leadership', 'Management'),
            'project management': ('Project Management', 'Management'),
            'kanban': ('Kanban', 'Management'),
            # Data Engineering
            'apache spark': ('Apache Spark', 'Data Engineering'),
            'spark': ('Apache Spark', 'Data Engineering'),
            'airflow': ('Apache Airflow', 'Data Engineering'),
            'etl': ('ETL', 'Data Engineering'), 'hadoop': ('Hadoop', 'Data Engineering'),
            'dbt': ('dbt', 'Data Engineering'),
            # Mobile
            'react native': ('React Native', 'Mobile'),
            'flutter': ('Flutter', 'Mobile'),
            'ios': ('iOS', 'Mobile'), 'android': ('Android', 'Mobile'),
            # Security
            'oauth': ('OAuth', 'Security'), 'jwt': ('JWT', 'Security'),
            'encryption': ('Encryption', 'Security'),
        }

    for alias, (canonical, domain) in canonical_map.items():
        if canonical.lower() in seen:
            continue
        escaped = re.escape(alias)
        pattern = rf'\b{escaped}\b'
        matches = list(re.finditer(pattern, text_lower, re.IGNORECASE))
        if matches:
            # Extract evidence
            m = matches[0]
            start = max(0, m.start() - 50)
            end = min(len(resume_text), m.end() + 50)
            evidence = resume_text[start:end].strip()
            confidence = min(0.5 + len(matches) * 0.1, 0.95)
            skills.append({
                'name': canonical,
                'domain': domain,
                'confidence': confidence,
                'detection_method': 'keyword_match',
                'evidence': [evidence],
                'frequency': len(matches)
            })
            seen.add(canonical.lower())

    return skills

def _split_resume_into_sections(text: str) -> list[dict[str, str]]:
    t = (text or "").replace("\r\n", "\n")
    if not t.strip():
        return []

    headings = [
        "summary",
        "objective",
        "experience",
        "work experience",
        "professional experience",
        "education",
        "skills",
        "projects",
        "certifications",
        "publications",
        "achievements",
    ]

    lines = t.split("\n")
    sections: list[dict[str, str]] = []
    current_name = "Full"
    buf: list[str] = []

    def flush():
        nonlocal buf, current_name
        txt = "\n".join(buf).strip()
        if txt:
            sections.append({"name": current_name, "text": txt})
        buf = []

    for line in lines:
        clean = (line or "").strip()
        lower = clean.lower()
        is_heading = False
        if clean and len(clean) <= 60:
            if lower in headings:
                is_heading = True
            elif re.fullmatch(r"[A-Z][A-Z &/\-]{2,}", clean):
                is_heading = True

        if is_heading:
            flush()
            current_name = clean.title()
            continue
        buf.append(line)

    flush()
    if not sections:
        return [{"name": "Full", "text": t}]
    return sections

def _build_grounded_answer(question: str, chunks: list[dict[str, Any]]) -> dict[str, Any]:
    q = (question or "").strip()
    evidence = []
    for ch in chunks[:6]:
        snippet = (ch.get("text") or "").strip().replace("\n", " ")
        if len(snippet) > 280:
            snippet = snippet[:277] + "..."
        evidence.append(
            {
                "chunk_id": ch.get("chunk_id"),
                "section": ch.get("section"),
                "idx": ch.get("idx"),
                "snippet": snippet,
            }
        )
    answer = "\n".join([e["snippet"] for e in evidence]) if evidence else "No grounded evidence found."
    if q:
        answer = answer
    return {"answer": answer, "evidence": evidence}

_resume_vector_store = None
_resume_llm = None
_resume_embeddings = None

def _chunk_text(text: str, chunk_size: int = 2000, overlap: int = 200) -> list[str]:
    if not text:
        return []
    chunks = []
    start = 0
    length = len(text)
    while start < length:
        end = min(start + chunk_size, length)
        chunk = text[start:end]
        if chunk.strip():
            chunks.append(chunk)
        if end >= length:
            break
        start = max(end - overlap, 0)
    return chunks

def _get_resume_vector_store():
    global _resume_vector_store, _resume_embeddings
    if _resume_vector_store is not None:
        return _resume_vector_store
    if Neo4jVector is None or OpenAIEmbeddings is None:
        raise RuntimeError("LangChain Neo4j dependencies not available")
    openai_key = os.getenv("OPENAI_API_KEY")
    if not openai_key:
        raise RuntimeError("OPENAI_API_KEY not set")
    _resume_embeddings = OpenAIEmbeddings(
        openai_api_key=openai_key,
        model=os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")
    )
    _resume_vector_store = Neo4jVector(
        embedding=_resume_embeddings,
        url=os.getenv("NEO4J_URI", "bolt://localhost:7687"),
        username=os.getenv("NEO4J_USER", "neo4j"),
        password=os.getenv("NEO4J_PASSWORD", "password"),
        index_name="resumeChunks",
        node_label="ResumeChunk",
        text_node_property="text",
        embedding_node_property="embedding",
        search_type="hybrid"
    )
    return _resume_vector_store

def _get_resume_llm():
    global _resume_llm
    if _resume_llm is not None:
        return _resume_llm
    if ChatOpenAI is None:
        raise RuntimeError("LangChain OpenAI dependencies not available")
    openai_key = os.getenv("OPENAI_API_KEY")
    if not openai_key:
        raise RuntimeError("OPENAI_API_KEY not set")
    _resume_llm = ChatOpenAI(
        openai_api_key=openai_key,
        model=os.getenv("OPENAI_MODEL", "gpt-3.5-turbo"),
        temperature=0.2
    )
    return _resume_llm

def _index_resume_vectors(resume_id: str, sections: list[dict[str, str]], chunk_size: int = 2000, overlap: int = 200):
    connector = get_connector()
    connector.execute_query(
        "MATCH (c:ResumeChunk {resume_id: $resume_id}) DETACH DELETE c",
        resume_id=resume_id
    )
    vector_store = _get_resume_vector_store()
    texts = []
    metadatas = []
    ids = []
    for section in sections:
        section_name = section.get("name", "Section")
        for idx, chunk in enumerate(_chunk_text(section.get("text", ""), chunk_size=chunk_size, overlap=overlap)):
            chunk_id = f"{resume_id}:{section_name}:{idx}:{uuid.uuid4().hex}"
            texts.append(chunk)
            metadatas.append(
                {
                    "resume_id": resume_id,
                    "section": section_name,
                    "idx": idx,
                    "chunk_id": chunk_id
                }
            )
            ids.append(chunk_id)
    if texts:
        vector_store.add_texts(texts=texts, metadatas=metadatas, ids=ids)
        for chunk_id in ids:
            connector.execute_query(
                """
                MATCH (r:Resume) WHERE elementId(r) = $resume_id
                MATCH (c:ResumeChunk {chunk_id: $chunk_id})
                MERGE (r)-[:HAS_RAG_CHUNK]->(c)
                """,
                resume_id=resume_id,
                chunk_id=chunk_id
            )

def _openai_rag_with_jd(resume_id: str, job_description: str) -> Dict[str, Any]:
    """
    Use OpenAI to perform RAG against a job description using resume chunks.
    Returns structured match analysis.
    """
    openai_key = os.getenv("OPENAI_API_KEY")
    if not openai_key:
        raise RuntimeError("OPENAI_API_KEY not set")
    base_url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    model = os.getenv("OPENAI_MODEL", "gpt-3.5-turbo")

    # Get connector instance
    connector = get_connector()
    
    # Retrieve relevant chunks via fulltext
    candidates = connector.search_resume_chunks_fulltext(resume_id, job_description, limit=8)
    if not candidates:
        return {"match_score": 0, "analysis": "No relevant content found", "evidence": []}

    # Build context from chunks
    context = "\n\n---\n\n".join([f"Section: {c['section']}\n{c['text']}" for c in candidates])

    system_prompt = (
        "You are an expert recruiter. Given a resume and a job description, "
        "provide a concise analysis: 1) Overall match percentage (0-100), "
        "2) Key strengths that match, 3) Gaps/missing qualifications, "
        "4) Recommendation. Return JSON only."
    )
    user_prompt = f"Job Description:\n{job_description}\n\nResume Content:\n{context}\n\nAnalyze the match."

    body = {
        "model": model,
        "temperature": 0.2,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "response_format": {"type": "json_object"},
    }
    req = urllib.request.Request(
        f"{base_url}/chat/completions",
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {openai_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    content = (data.get("choices") or [{}])[0].get("message", {}).get("content", "{}")
    try:
        analysis = json.loads(content)
    except json.JSONDecodeError:
        analysis = {"analysis": content, "match_score": 50}
    evidence = [{"chunk_id": c["chunk_id"], "section": c["section"], "snippet": c["text"][:300]} for c in candidates]
    analysis["evidence"] = evidence
    return analysis

def _openai_generate_cypher(question: str) -> str:
    hf_token = os.getenv("HUGGINGFACE_TOKEN")
    if not hf_token:
        raise RuntimeError("HUGGINGFACE_TOKEN not set")
    model = os.getenv("HF_CYPHER_MODEL", "microsoft/DialoGPT-medium")
    api_url = f"https://api-inference.huggingface.co/models/{model}"

    system = (
        "You generate ONLY a Cypher query. "
        "Schema is strictly limited to labels Resume, Chunk, Skill and relationships SECTION, NEXT, HAS_SKILL, SIMILAR_TO. "
        "Do not use APOC. Do not use other labels or relationships. "
        "Return only Cypher, no backticks, no explanations."
    )
    user = (
        "Task: Generate a Cypher query to help answer the question using the allowed schema. "
        "The query must accept $resume_id and $q as parameters where appropriate. "
        "Question: " + (question or "")
    )
    prompt = f"{system}\n\n{user}"

    payload = {"inputs": prompt, "parameters": {"temperature": 0.0, "max_new_tokens": 128}}
    req = urllib.request.Request(
        api_url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {hf_token}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if isinstance(data, list) and data and "generated_text" in data[0]:
        content = data[0]["generated_text"]
    elif isinstance(data, dict) and "generated_text" in data:
        content = data["generated_text"]
    else:
        content = ""
    # Strip the prompt if the model echoes it
    if prompt in content:
        content = content.replace(prompt, "").strip()
    return str(content).strip()

def _cypher_is_schema_locked(query: str) -> bool:
    if not query or not isinstance(query, str):
        return False
    bad = re.search(r"\bapoc\b|\bLOAD\s+CSV\b|\bCALL\b", query, re.IGNORECASE)
    if bad:
        return False
    allowed_labels = {"Resume", "Chunk", "Skill"}
    allowed_rels = {"SECTION", "NEXT", "HAS_SKILL", "SIMILAR_TO"}
    labels = set(re.findall(r"\([A-Za-z]\w*\s*:\s*([A-Za-z_]\w*)", query))
    rels = set(re.findall(r"\[:\s*([A-Za-z_]\w*)", query))
    if any(l not in allowed_labels for l in labels):
        return False
    if any(r not in allowed_rels for r in rels):
        return False
    return True

# ============================================================================
# Error Handlers
# ============================================================================

@app.errorhandler(404)
def not_found(error):
    """Handle 404 errors with JSON response and logging."""
    requested_path = request.path
    logger.warning(f"404 Not Found: {request.method} {requested_path}")
    logger.warning(f"  Available API endpoints start with /api/")
    logger.warning(f"  Request from: {request.remote_addr}")
    
    return jsonify({
        "error": "Not Found",
        "message": f"The requested resource does not exist: {requested_path}",
        "path": requested_path,
        "method": request.method
    }), 404

@app.errorhandler(Exception)
def handle_exception(e):
    """Handle all unhandled exceptions with detailed JSON response."""
    import traceback
    logger.error(f"Unhandled Exception: {str(e)}")
    logger.error(traceback.format_exc())
    
    response = {
        "error": "Internal Server Error",
        "message": str(e),
        "traceback": traceback.format_exc() if os.getenv("FLASK_DEBUG", "True").lower() == "true" else None
    }
    return jsonify(response), 500

# ============================================================================
# API Endpoints
# ============================================================================

@app.route('/api', methods=['GET'])
@app.route('/api/', methods=['GET'])
def api_root():
    """
    API root - lists all available endpoints.
    """
    endpoints = []
    for rule in app.url_map.iter_rules():
        if rule.endpoint != 'static' and '/api' in str(rule):
            endpoints.append({
                'path': str(rule),
                'methods': list(rule.methods - {'OPTIONS', 'HEAD'})
            })
    
    endpoints_sorted = sorted(endpoints, key=lambda x: x['path'])
    
    return jsonify({
        "status": "API is running",
        "version": "1.0.0",
        "total_endpoints": len(endpoints_sorted),
        "endpoints": endpoints_sorted
    }), 200

@app.route('/api/health', methods=['GET'])
def health_check():
    """
    Health check endpoint - super fast, returns immediately.
    """
    return jsonify({
        "status": "healthy",
        "version": "1.0.0"
    }), 200

@app.route('/api/status', methods=['GET'])
def status_check():
    """
    Detailed status check including database connectivity.
    """
    try:
        connector = get_connector()
        if connector and hasattr(connector, 'connected') and connector.connected:
            # Simple query to verify database connectivity
            connector.execute_query("RETURN 1 as test")
            return jsonify({
                "status": "healthy",
                "database": "connected",
                "version": "1.0.0"
            }), 200
        else:
            return jsonify({
                "status": "healthy",
                "database": "disconnected",
                "version": "1.0.0",
                "message": "Running in offline mode"
            }), 200
    except Exception as e:
        logger.error(f"Status check failed: {str(e)}")
        return jsonify({
            "status": "healthy",
            "database": "disconnected",
            "version": "1.0.0",
            "message": "Running in offline mode"
        }), 200

@app.route('/api/debug', methods=['GET'])
def debug_info():
    """
    Debug endpoint - provides diagnostic information.
    Useful for troubleshooting 404 and connection issues.
    """
    # Get all registered routes
    api_routes = []
    for rule in app.url_map.iter_rules():
        if rule.endpoint != 'static' and '/api' in str(rule):
            api_routes.append({
                'path': str(rule),
                'methods': sorted(list(rule.methods - {'OPTIONS', 'HEAD'}))
            })
    
    # Check environment
    import platform
    env_info = {
        'python_version': platform.python_version(),
        'platform': platform.platform(),
        'debug_mode': os.getenv("FLASK_DEBUG", "False").lower() == "true",
        'port': int(os.getenv("FLASK_PORT", 5001)),
    }
    
    # Check database
    db_info = {
        'neo4j_uri': os.getenv("NEO4J_URI", "Not set"),
        'has_connector': _connector_module is not None,
    }
    
    try:
        connector = get_connector()
        if connector:
            db_info['connected'] = hasattr(connector, 'connected') and connector.connected
        else:
            db_info['connected'] = False
    except Exception as e:
        db_info['error'] = str(e)
        db_info['connected'] = False
    
    return jsonify({
        "debug_info": {
            "environment": env_info,
            "database": db_info,
            "api_routes_count": len(api_routes),
            "api_routes": sorted(api_routes, key=lambda x: x['path'])
        }
    }), 200

@app.route('/api/resumes', methods=['GET'])
def get_resumes():
    """
    Get list of all available resumes.
    """
    try:
        connector = get_connector()
        if not connector or not hasattr(connector, 'connected') or not connector.connected:
            logger.warning("Neo4j not connected, returning empty resume list")
            return jsonify([]), 200
            
        resumes = connector.get_all_resumes()
        
        logger.info(f"Retrieved {len(resumes)} resumes")
        return jsonify(resumes), 200
        
    except Exception as e:
        logger.error(f"Error fetching resumes: {str(e)}")
        # Return empty array instead of error to allow frontend to work
        return jsonify([]), 200

@app.route('/api/graph', methods=['GET'])
def get_graph():
    """
    Get complete T-shape graph data for a specific resume.
    """
    try:
        # Get resume ID from query parameter
        resume_id = request.args.get('resume_id', type=str)
        if not resume_id:
            return jsonify({
                "error": "Missing parameter",
                "message": "resume_id query parameter is required"
            }), 400
        
        # Get optional confidence threshold filter
        confidence_threshold = request.args.get('confidence_threshold', type=float)
        
        connector = get_connector()
        if not connector or not hasattr(connector, 'connected') or not connector.connected:
            return jsonify({
                "error": "Database not connected",
                "message": "Neo4j is not available"
            }), 503
            
        graph_data = connector.get_resume_graph(resume_id)
        
        if not graph_data or (isinstance(graph_data, dict) and not graph_data.get('nodes')):
            return jsonify({
                "error": "Resume not found",
                "message": f"No graph data found for resume {resume_id}"
            }), 404
        
        # Apply confidence filtering if specified
        if confidence_threshold is not None:
            original_count = len(graph_data['nodes'])
            graph_data['nodes'] = [
                node for node in graph_data['nodes']
                if node['confidence'] >= confidence_threshold
            ]
            
            # Filter edges to only include nodes that passed the threshold
            valid_node_ids = {node['id'] for node in graph_data['nodes']}
            graph_data['edges'] = [
                edge for edge in graph_data['edges']
                if edge['source'] in valid_node_ids and edge['target'] in valid_node_ids
            ]
            
            logger.info(f"Filtered {original_count - len(graph_data['nodes'])} nodes below threshold {confidence_threshold}")
        
        logger.info(f"Retrieved graph for resume {resume_id}: {len(graph_data['nodes'])} nodes, {len(graph_data['edges'])} edges")
        return jsonify(graph_data), 200
        
    except Exception as e:
        logger.error(f"Error fetching graph for resume {resume_id}: {str(e)}")
        return jsonify({
            "error": "Failed to fetch graph data",
            "message": str(e)
        }), 500

@app.route('/api/metrics', methods=['GET'])
def get_metrics():
    """
    Get T-shape metrics for a specific resume.
    """
    try:
        # Get resume ID from query parameter
        resume_id = request.args.get('resume_id', type=str)
        if not resume_id:
            return jsonify({
                "error": "Missing parameter",
                "message": "resume_id query parameter is required"
            }), 400
        
        connector = get_connector()
        if not connector or not hasattr(connector, 'connected') or not connector.connected:
            return jsonify({
                "error": "Database not connected",
                "message": "Neo4j is not available"
            }), 503
            
        metrics = connector.get_resume_metrics(resume_id)
        
        if not metrics:
            return jsonify({
                "error": "Resume not found",
                "message": f"No metrics found for resume {resume_id}"
            }), 404
        
        logger.info(f"Retrieved metrics for resume {resume_id}: {metrics['classification']}")
        return jsonify(metrics), 200
        
    except Exception as e:
        logger.error(f"Error fetching metrics for resume {resume_id}: {str(e)}")
        return jsonify({
            "error": "Failed to fetch metrics",
            "message": str(e)
        }), 500

@app.route('/api/skill/<skill_id>', methods=['GET'])
def get_skill(skill_id: str):
    """
    Get detailed information for a specific skill.
    """
    try:
        connector = get_connector()
        skill_details = connector.get_skill_details(skill_id)
        
        if skill_details is None:
            return jsonify({
                "error": "Skill not found",
                "message": f"No skill found with id {skill_id}"
            }), 404
        
        logger.info(f"Retrieved details for skill {skill_id}")
        return jsonify(skill_details), 200
        
    except Exception as e:
        logger.error(f"Error fetching skill {skill_id}: {str(e)}")
        return jsonify({
            "error": "Failed to fetch skill details",
            "message": str(e)
        }), 500

@app.route('/api/upload', methods=['POST'])
def upload_resume():
    """
    Upload and process a resume PDF with HuggingFace skill validation.
    """
    try:
        if 'file' not in request.files:
            return jsonify({"error": "No file provided"}), 400
        
        file = request.files['file']
        if file.filename == '' or not allowed_file(file.filename):
            return jsonify({"error": "Invalid file"}), 400
        
        filename = secure_filename(file.filename)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        unique_filename = f"{timestamp}_{filename}"
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], unique_filename)
        file.save(filepath)
        
        resume_text = extract_text_from_pdf(filepath)
        
        candidate_name = request.form.get('candidate_name', filename.replace('.pdf', '').replace('_', ' ').title())
        
        validator = get_validator()
        skills = validator.extract_skills(resume_text)
        
        connector = get_connector()
        
        # Create Resume node
        resume_query = "CREATE (r:Resume {filename: $filename, upload_date: datetime($upload_date), candidate_name: $candidate_name, text_content: $text_content}) RETURN elementId(r) as resume_id"
        result = connector.execute_query(resume_query, filename=filename, upload_date=datetime.now().isoformat(), candidate_name=candidate_name, text_content=resume_text[:5000])
        resume_id = result[0]['resume_id']
        
        try:
            sections = _split_resume_into_sections(resume_text)
            connector.upsert_resume_chunks(resume_id, sections, chunk_size=2000, overlap=200)
            _index_resume_vectors(resume_id, sections, chunk_size=2000, overlap=200)
        except Exception as e:
            logger.warning(f"Chunk graph creation skipped: {e}")
        
        # Create Skill nodes and relationships
        for skill in skills:
            skill_query = """
            MATCH (r:Resume) WHERE elementId(r) = $resume_id
            MERGE (s:Skill {name: $name})
            ON CREATE SET s.domain = $domain, s.confidence_score = $confidence, s.detection_method = $detection_method, s.evidence_text = $evidence
            CREATE (r)-[:HAS_SKILL]->(s)
            """
            evidence_payload = skill.get('evidence', [])[:3]
            section_payload = [entry['snippet'] for entry in skill.get('sectionEvidence', [])[:2]]
            connector.execute_query(
                skill_query,
                resume_id=resume_id,
                name=skill['name'],
                domain=skill['domain'],
                confidence=skill['confidence'],
                detection_method=skill['detection_method'],
                evidence=evidence_payload + section_payload
            )
        
        # Similarities
        for i, s1 in enumerate(skills):
            for s2 in skills[i+1:]:
                similarity = validator.calculate_skill_similarity(s1['name'], s2['name'])
                if similarity > 0.5:
                    sim_query = "MATCH (sk1:Skill {name: $n1}), (sk2:Skill {name: $n2}) MERGE (sk1)-[r:SIMILAR_TO]-(sk2) SET r.similarity_score = $sim"
                    connector.execute_query(sim_query, n1=s1['name'], n2=s2['name'], sim=similarity)
        
        return jsonify({
            "resumeId": resume_id,
            "filename": filename,
            "candidateName": candidate_name,
            "skillsExtracted": len(skills),
            "status": "success"
        }), 201
        
    except Exception as e:
        logger.error(f"Error processing resume: {str(e)}")
        return jsonify({"error": "Failed to process resume", "message": str(e)}), 500

@app.route('/api/process-standalone', methods=['POST'])
def process_standalone():
    """
    Stateless resume processing with HuggingFace.
    """
    try:
        if 'file' not in request.files:
            return jsonify({"error": "No file provided"}), 400
        
        file = request.files['file']
        if not file or file.filename == '' or not allowed_file(file.filename):
            return jsonify({"error": "Invalid file"}), 400
        
        filename = secure_filename(file.filename)
        temp_path = os.path.join(app.config['UPLOAD_FOLDER'], f"temp_{filename}")
        file.save(temp_path)
        
        try:
            resume_text = extract_text_from_pdf(temp_path)
            
            # Try to get validator, but handle gracefully if it fails
            validator = None
            try:
                validator = get_validator()
                skills = validator.extract_skills(resume_text)
            except Exception as validator_error:
                logger.warning(f"Validator failed, using fallback: {str(validator_error)}")
                # Fallback: simple keyword-based extraction
                skills = _fallback_skill_extraction(resume_text)
            
            # Form graph nodes
            nodes = []
            for i, skill in enumerate(skills):
                nodes.append({
                    "id": f"local_{i}",
                    "label": skill['name'],
                    "type": "skill",
                    "domain": skill['domain'],
                    "confidence": float(skill['confidence']),
                    "detectionMethod": skill['detection_method'],
                    "evidence": skill.get('evidence', []),
                    "sectionEvidence": skill.get('sectionEvidence', []),
                    "confidenceBreakdown": skill.get('confidence_breakdown'),
                    "graphMetrics": {"centrality": 0.5, "clustering": 0.5, "pageRank": 0.5},
                    "roleRelevance": 0.5
                })
            
            edges = []
            for i, node1 in enumerate(nodes):
                for j, node2 in enumerate(nodes[i+1:]):
                    if validator:
                        try:
                            similarity = validator.calculate_skill_similarity(node1['label'], node2['label'])
                            if similarity > 0.5:
                                edges.append({
                                    "source": node1['id'],
                                    "target": node2['id'],
                                    "type": "semantic_similarity",
                                    "weight": similarity
                                })
                        except Exception as sim_error:
                            logger.warning(f"Skill similarity calculation failed: {sim_error}")
            
            domain_map = {}
            for skill in skills:
                d = skill['domain']
                if d not in domain_map:
                    domain_map[d] = {"name": d, "skillCount": 0, "totalConfidence": 0}
                domain_map[d]["skillCount"] += 1
                domain_map[d]["totalConfidence"] += skill['confidence']
            
            domains = []
            for d_name, d_data in domain_map.items():
                domains.append({
                    "name": d_name,
                    "skillCount": d_data["skillCount"],
                    "avgConfidence": d_data["totalConfidence"] / d_data["skillCount"]
                })
            
            profile_summary = _summarize_shape_profile(skills)
            depth_score = profile_summary['depth'] * 10
            breadth_score = profile_summary['breadth']
            resume_score = profile_summary['resumeScore']

            metrics = {
                "depthScore": float(round(depth_score, 1)),
                "breadthScore": int(breadth_score),
                "classification": profile_summary['classification'],
                "resumeScore": resume_score,
                "domainStats": [{"domain": d['name'], "confidence": float(d['avgConfidence'])} for d in domains],
                "shapeVector": profile_summary['shapeVector'],
                "dominantDomains": profile_summary['dominantDomains']
            }
            
            # Try to get RAG manager for analysis, but handle gracefully if it fails
            try:
                rag_mgr = get_rag_manager()
                analysis = rag_mgr.analyze_profile(resume_text[:4000])
            except Exception as rag_error:
                logger.warning(f"RAG manager failed, using fallback analysis: {str(rag_error)}")
                # Fallback analysis
                analysis = {
                    "role": "Technical Professional",
                    "improvements": ["Continue building depth in core skills", "Expand cross-functional knowledge"],
                    "summary": "Strong technical background with demonstrated skills across multiple domains.",
                    "classification": profile_summary['classification'] or ("T-shaped" if breadth_score >= 4 else "I-shaped")
                }

            analysis.update({
                "shape": profile_summary['classification'],
                "skillHighlights": profile_summary['topSkills'],
                "missingSkills": profile_summary['missingSkills'],
                "role": profile_summary['bestRole'],
                "specialization": profile_summary['specialization'],
                "confidence": profile_summary['confidence'],
                "roleConfidence": profile_summary['roleConfidence']
            })
            
            candidate_name = request.form.get('candidate_name', filename.replace('.pdf', '').replace('_', ' ').title())

            return jsonify({
                "nodes": nodes,
                "edges": edges,
                "domains": domains,
                "metrics": metrics,
                "analysis": analysis,
                "metadata": {
                    "filename": filename,
                    "candidateName": candidate_name,
                    "processedAt": datetime.now().isoformat(),
                    "textContent": resume_text,
                    "localMode": True,
                    "profileSummary": profile_summary
                }
            }), 200
            
        finally:
            if os.path.exists(temp_path):
                try: os.remove(temp_path)
                except: pass
                
    except Exception as e:
        logger.error(f"Error in standalone processing: {str(e)}")
        return jsonify({"error": "Processing failed", "message": str(e)}), 500

@app.route('/api/compare', methods=['POST'])
def compare_resumes():
    """Compare multiple resumes side-by-side."""
    try:
        data = request.get_json()
        resume_ids = data.get('resume_ids', [])
        
        if not resume_ids or len(resume_ids) < 2:
            return jsonify({"error": "Invalid request", "message": "Provide at least 2 IDs"}), 400
        
        connector = get_connector()
        comparison_data = []
        
        for resume_id in resume_ids:
            metrics = connector.get_resume_metrics(resume_id)
            graph = connector.get_resume_graph(resume_id)
            comparison_data.append({
                "resumeId": resume_id,
                "metrics": metrics,
                "skillCount": len(graph['nodes']),
                "domainCount": len(graph['domains'])
            })
        
        return jsonify(comparison_data), 200
    except Exception as e:
        logger.error(f"Error comparing resumes: {str(e)}")
        return jsonify({"error": "Failed to compare", "message": str(e)}), 500

@app.route('/api/process-10k', methods=['POST'])
def process_10k_upload():
    """Process a 10-K JSON file using the RAG method."""
    try:
        if 'file' not in request.files:
            return jsonify({"error": "No file provided"}), 400
        
        file = request.files['file']
        if file.filename == '':
            return jsonify({"error": "No file selected"}), 400
        
        if not file.filename.lower().endswith('.json'):
            return jsonify({"error": "Only JSON files are supported"}), 400

        filename = secure_filename(file.filename)
        temp_path = os.path.join(app.config['UPLOAD_FOLDER'], f"10k_{filename}")
        file.save(temp_path)
        
        try:
            with open(temp_path, 'r') as f:
                json_data = json.load(f)
            
            rag_mgr = get_rag_manager()
            chunk_count = rag_mgr.process_10k_json(json_data, filename)
            
            return jsonify({
                "message": "10-K processed successfully",
                "filename": filename,
                "chunks": chunk_count,
                "status": "Vector index built"
            }), 200
            
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)
                
    except Exception as e:
        logger.error(f"Error processing 10-K: {str(e)}")
        return jsonify({"error": "10-K processing failed", "message": str(e)}), 500

@app.route('/api/analyze-detailed', methods=['POST'])
def analyze_detailed():
    """Detailed profile analysis for Bento Box view."""
    try:
        data = request.get_json()
        text = data.get('text', '')
        is_team = data.get('is_team', False)
        
        if not text:
            return jsonify({"error": "No text provided"}), 400
        
        try:
            rag_mgr = get_rag_manager()
            analysis = rag_mgr.analyze_profile(text, is_team=is_team)
        except Exception as e:
            logger.warning(f"RAG manager failed, using fallback analysis: {str(e)}")
            analysis = {
                "role": "Technical Professional",
                "improvements": ["Continue building depth in core skills", "Expand cross-functional knowledge"],
                "summary": "Technical professional profile.",
                "classification": "T-shaped"
            }
        
        return jsonify(analysis), 200
    except Exception as e:
        logger.error(f"Detailed analysis error: {e}")
        return jsonify({"error": str(e)}), 500

@app.route('/api/interview', methods=['POST'])
def interview_bot():
    """Generate interview questions."""
    try:
        data = request.get_json()
        text = data.get('text', '')
        role = data.get('role', 'Software Engineer')
        
        if not text:
            return jsonify({"error": "No profile text provided"}), 400
        
        try:
            rag_mgr = get_rag_manager()
            questions = rag_mgr.generate_interview_questions(text, role)
        except Exception as e:
            logger.warning(f"Interview generation failed: {str(e)}")
            questions = [
                "Can you describe your most relevant project?",
                "What technical skills are you most proficient in?",
                "How do you approach learning new technologies?",
                "Tell us about a challenge you overcame.",
                "What interests you about this role?"
            ]
        
        return jsonify({"questions": questions}), 200
    except Exception as e:
        logger.error(f"Interview generation error: {e}")
        return jsonify({"error": str(e)}), 500

@app.route('/api/chat', methods=['POST'])
def chat():
    """RAG Chat endpoint."""
    try:
        data = request.get_json()
        question = data.get('question')
        filename = data.get('filename')
        
        if not question or not filename:
            return jsonify({"error": "Missing question or filename"}), 400
        
        try:
            rag_mgr = get_rag_manager()
            answer = rag_mgr.ask_question(question, filename)
        except Exception as e:
            logger.warning(f"RAG chat failed: {str(e)}")
            answer = "I'm unable to answer that question right now. Please try a different question."
        
        return jsonify({
            "question": question,
            "answer": answer,
            "source": filename
        }), 200
    except Exception as e:
        logger.error(f"Error in chat: {str(e)}")
        return jsonify({"error": "Chat failed", "message": str(e)}), 500

@app.route('/api/team-analysis', methods=['POST'])
def team_analysis():
    """Process multiple resumes and return an aggregated team graph."""
    try:
        if 'files' not in request.files:
            return jsonify({"error": "No files provided"}), 400
        
        files = request.files.getlist('files')
        if not files or len(files) == 0:
            return jsonify({"error": "Empty file list"}), 400

        all_nodes = []
        edges = []
        teammates = []
        full_text_aggregate = ""
        
        validator = get_validator()
        
        for file in files:
            if file.filename == '' or not allowed_file(file.filename):
                continue
                
            filename = secure_filename(file.filename)
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], f"team_{filename}")
            file.save(filepath)
            
            try:
                resume_text = extract_text_from_pdf(filepath)
                full_text_aggregate += "\n" + resume_text
                skills = validator.extract_skills(resume_text)
                profile_summary = _summarize_shape_profile(skills)
                
                # Extract role for this teammate
                try:
                    teammate_analysis = get_rag_manager().analyze_profile(resume_text[:2000])
                except Exception as member_err:
                    logger.warning(f"Per-resume analysis fallback: {member_err}")
                    teammate_analysis = {
                        "role": profile_summary['bestRole'],
                        "summary": "Analysis unavailable",
                        "improvements": []
                    }
                teammate_analysis.update({
                    "shape": profile_summary['classification'],
                    "role": profile_summary['bestRole'],
                    "missingSkills": profile_summary['missingSkills'],
                    "skillHighlights": profile_summary['topSkills'],
                    "specialization": profile_summary['specialization'],
                    "confidence": profile_summary['confidence']
                })
                teammates.append({
                    "name": filename,
                    "role": teammate_analysis.get("role", "Engineer"),
                    "shape": teammate_analysis.get("shape"),
                    "missingSkills": teammate_analysis.get("missingSkills", []),
                    "specialization": teammate_analysis.get("specialization"),
                    "skillHighlights": teammate_analysis.get("skillHighlights", [])
                })
                
                # Create Person Node
                person_id = f"person_{len(all_nodes)}"
                person_node = {
                    "id": person_id,
                    "label": filename.replace('team_', '').replace('.pdf', '').replace('_', ' ').title(),
                    "type": "person",
                    "domain": "Teammate",
                    "confidence": 1.0,
                    "role": teammate_analysis.get("role", "Engineer"),
                    "shape": profile_summary['classification'],
                    "specialization": profile_summary['specialization']
                }
                all_nodes.append(person_node)
                
                for skill in skills:
                    skill_name = skill['name']
                    best_match = None
                    max_sim = 0
                    
                    for n in all_nodes:
                        if n['type'] != 'skill': continue 
                        if n['label'].lower() == skill_name.lower():
                            best_match = n
                            break
                        sim = validator.calculate_skill_similarity(n['label'], skill_name)
                        if sim > 0.9 and sim > max_sim:
                            max_sim = sim
                            best_match = n
                    
                    target_skill_id = ""
                    if best_match:
                        mentions = best_match.get('mentions', 0)
                        new_conf = float(skill['confidence'])
                        best_match['confidence'] = ((best_match['confidence'] * mentions) + new_conf) / (mentions + 1)
                        best_match['mentions'] = mentions + 1
                        if filename not in best_match.get('candidates', []):
                            best_match.setdefault('candidates', []).append(filename)
                        target_skill_id = best_match['id']
                    else:
                        new_id = f"skill_{len(all_nodes)}"
                        target_skill_id = new_id
                        all_nodes.append({
                            "id": new_id,
                            "label": skill['name'],
                            "type": "skill",
                            "domain": skill['domain'],
                            "confidence": float(skill['confidence']),
                            "mentions": 1,
                            "candidates": [filename],
                            "graphMetrics": {"centrality": 0.5, "clustering": 0.5, "pageRank": 0.5},
                            "roleRelevance": 0.5
                        })
                    
                    edges.append({
                        "source": person_id,
                        "target": target_skill_id,
                        "type": "HAS_SKILL",
                        "weight": float(skill['confidence'])
                    })

            finally:
                if os.path.exists(filepath):
                    os.remove(filepath)

        # Aggregate domains
        domain_list = list(set(n['domain'] for n in all_nodes if n['type'] == 'skill'))
        domains = []
        for d in domain_list:
            d_nodes = [n for n in all_nodes if n.get('domain') == d]
            domains.append({
                "name": d,
                "skillCount": len(d_nodes),
                "avgConfidence": sum(n['confidence'] for n in d_nodes) / len(d_nodes)
            })

        # Compute similarity edges for team view
        if len(all_nodes) > 1:
            skill_nodes = [n for n in all_nodes if n['type'] == 'skill']
            for i in range(len(skill_nodes)):
                for j in range(i + 1, len(skill_nodes)):
                    similarity = validator.calculate_skill_similarity(skill_nodes[i]['label'], skill_nodes[j]['label'])
                    if similarity > 0.6: 
                        edges.append({
                            "source": skill_nodes[i]['id'],
                            "target": skill_nodes[j]['id'],
                            "type": "team_semantic_similarity",
                            "weight": float(similarity)
                        })

        team_insights = _aggregate_team_insights(teammates)

        try:
            rag_mgr = get_rag_manager()
            team_analysis_data = rag_mgr.analyze_profile(full_text_aggregate[:4000], is_team=True)
        except Exception as rag_error:
            logger.warning(f"Team RAG analysis failed: {str(rag_error)}")
            team_analysis_data = {
                "classification": f"Collaborative Team Profile (Domains: {', '.join(d['name'] for d in domains[:3])})",
                "summary": "Team has strong complementary skills across multiple domains.",
                "improvements": ["Continue building team cohesion", "Share knowledge across domains"]
            }

        team_analysis_data.setdefault('shapeHistogram', team_insights['shapeHistogram'])
        team_analysis_data.setdefault('missingSkills', team_insights['missingSkills'])
        team_analysis_data.setdefault('dominantSpecialization', team_insights['dominantSpecialization'])
        team_analysis_data.setdefault('teamTypeDescription', team_insights['teamTypeDescription'])

        return jsonify({
            "nodes": all_nodes,
            "edges": edges,
            "domains": domains,
            "metrics": {
                "breadthScore": len(domains),
                "depthScore": float(round(max((d['avgConfidence'] for d in domains), default=0) * 10, 1)),
                "classification": team_analysis_data.get("classification", "Collaborative Team Profile")
            },
            "teammates": teammates,
            "teamInsights": team_insights,
            "analysis": team_analysis_data,
            "metadata": {
                "fileCount": len(files),
                "processedAt": datetime.now().isoformat(),
                "edgeCount": len(edges)
            }
        }), 200

    except Exception as e:
        logger.error(f"Team analysis error: {str(e)}")
        return jsonify({"error": "Team analysis failed", "message": str(e)}), 500

@app.route('/api/query', methods=['POST'])
def custom_query():
    """Execute custom Cypher query."""
    try:
        data = request.get_json()
        query = data.get('query')
        if not query:
            return jsonify({"error": "No query provided"}), 400
            
        connector = get_connector()
        results = connector.execute_query(query)
        return jsonify(results), 200
    except Exception as e:
        logger.error(f"Custom query error: {str(e)}")
        return jsonify({"error": "Query failed", "message": str(e)}), 500

@app.route('/api/save-processed', methods=['POST'])
def save_processed():
    """Save processed local resume data to Neo4j."""
    try:
        data = request.get_json()
        metadata = data.get('metadata')
        nodes = data.get('nodes', [])
        
        if not metadata or not nodes:
            return jsonify({"error": "Missing data"}), 400
            
        connector = get_connector()
        candidate_name = metadata.get('candidateName', metadata.get('filename', 'Unknown'))
        
        resume_query = "CREATE (r:Resume {filename: $filename, upload_date: datetime(), candidate_name: $candidate_name, source: 'local_upload'}) RETURN elementId(r) as resume_id"
        result = connector.execute_query(resume_query, filename=metadata['filename'], candidate_name=candidate_name)
        resume_id = result[0]['resume_id']
        
        try:
            text_content = metadata.get("textContent")
            if text_content:
                sections = _split_resume_into_sections(str(text_content))
                connector.upsert_resume_chunks(resume_id, sections, chunk_size=2000, overlap=200)
                _index_resume_vectors(resume_id, sections, chunk_size=2000, overlap=200)
        except Exception as e:
            logger.warning(f"Chunk graph creation skipped: {e}")
        
        for node in nodes:
            skill_query = "MATCH (r:Resume) WHERE elementId(r) = $resume_id MERGE (s:Skill {name: $name}) ON CREATE SET s.domain = $domain, s.confidence_score = $confidence CREATE (r)-[:HAS_SKILL]->(s)"
            connector.execute_query(skill_query, resume_id=resume_id, name=node['label'], domain=node['domain'], confidence=node['confidence'])
            
        return jsonify({"status": "success", "resumeId": resume_id}), 201
    except Exception as e:
        logger.error(f"Save error: {str(e)}")
        return jsonify({"error": "Save failed", "message": str(e)}), 500

@app.route('/api/job-match', methods=['POST'])
def job_match():
    """
    Perform OpenAI RAG analysis of a resume against a job description.
    Returns match score, strengths, gaps, recommendation, and evidence chunks.
    """
    try:
        data = request.get_json() or {}
        resume_id = data.get('resume_id')
        job_description = data.get('job_description', '').strip()
        if not resume_id or not job_description:
            return jsonify({"error": "Missing resume_id or job_description"}), 400
        result = _openai_rag_with_jd(resume_id, job_description)
        return jsonify(result), 200
    except Exception as e:
        logger.error(f"Job match error: {str(e)}")
        return jsonify({"error": "Job match failed", "message": str(e)}), 500

@app.route('/api/resume-query', methods=['POST'])
def resume_query():
    try:
        data = request.get_json() or {}
        resume_id = data.get('resume_id')
        question = data.get('question', '')
        window = int(data.get('window', 1))
        limit = int(data.get('limit', 4))

        if not resume_id:
            return jsonify({"error": "Missing resume_id"}), 400

        connector = get_connector()
        candidates = connector.search_resume_chunks_fulltext(resume_id, question, limit=limit)
        window_chunks: list[dict[str, Any]] = []
        seen = set()
        for c in candidates:
            cid = c.get('chunk_id')
            if not cid:
                continue
            expanded = connector.get_chunk_window(resume_id, cid, prev_hops=window, next_hops=window)
            for ch in expanded:
                key = ch.get('chunk_id')
                if key and key not in seen:
                    seen.add(key)
                    window_chunks.append(ch)

        result = _build_grounded_answer(question, window_chunks)
        return jsonify(result), 200
    except Exception as e:
        logger.error(f"Resume query error: {e}")
        return jsonify({"error": "Query failed", "message": str(e)}), 500

@app.route('/api/resume-chat', methods=['POST'])
def resume_chat():
    try:
        data = request.get_json() or {}
        resume_id = data.get('resume_id')
        question = (data.get('question') or "").strip()
        k = int(data.get('k', 6))

        if not resume_id or not question:
            return jsonify({"error": "Missing resume_id or question"}), 400

        vector_store = _get_resume_vector_store()
        llm = _get_resume_llm()
        docs = vector_store.similarity_search(question, k=k)
        docs = [doc for doc in docs if doc.metadata.get("resume_id") == resume_id]

        if not docs:
            return jsonify({
                "answer": "I don't have enough information to answer this question.",
                "source_chunks": [],
                "confidence": 0.2
            }), 200

        context = "\n\n---\n\n".join([doc.page_content for doc in docs])
        prompt = (
            "Use ONLY the following resume context to answer the question. "
            "If the answer is not in the context, say you don't know.\n\n"
            f"Context:\n{context}\n\nQuestion: {question}\nAnswer:"
        )
        response = llm.invoke(prompt)
        answer = response.content if hasattr(response, "content") else str(response)

        def _chunk_conf(meta: Dict[str, Any]) -> float:
            if meta is None:
                return 0.0
            if 'score' in meta:
                return float(meta['score'])
            if 'similarity' in meta:
                return float(meta['similarity'])
            if 'distance' in meta:
                return max(0.0, 1.0 - float(meta['distance']))
            return 0.0

        chunk_scores = [_chunk_conf(doc.metadata) for doc in docs]
        confidence = round(min(0.99, max(0.35, max(chunk_scores) if chunk_scores else 0.6)), 3)

        return jsonify({
            "answer": answer,
            "source_chunks": [
                {"text": doc.page_content, "metadata": doc.metadata}
                for doc in docs
            ],
            "confidence": confidence
        }), 200
    except Exception as e:
        logger.error(f"Resume chat error: {e}")
        return jsonify({"error": "Resume chat failed", "message": str(e)}), 500

@app.route('/api/resume-cypher', methods=['POST'])
def resume_cypher():
    try:
        data = request.get_json() or {}
        resume_id = data.get('resume_id')
        question = data.get('question', '')

        if not resume_id or not question:
            return jsonify({"error": "Missing resume_id or question"}), 400

        cypher = _openai_generate_cypher(question)
        if not _cypher_is_schema_locked(cypher):
            return jsonify({"error": "Generated query rejected by schema lock"}), 400

        connector = get_connector()
        rows = connector.execute_query(cypher, resume_id=resume_id, q=question)
        return jsonify({"answer": json.dumps(rows, default=str), "rows": rows}), 200
    except urllib.error.HTTPError as e:
        try:
            detail = e.read().decode('utf-8')
        except Exception:
            detail = str(e)
        return jsonify({"error": "LLM request failed", "message": detail}), 502
    except Exception as e:
        logger.error(f"Resume cypher error: {e}")
        return jsonify({"error": "Cypher generation failed", "message": str(e)}), 500

@app.before_request
def log_request():
    logger.info(f"{request.method} {request.path}")

@app.teardown_appcontext
def shutdown_session(exception=None):
    if exception:
        logger.error(f"Application context ended with exception: {str(exception)}")

def shutdown_handler():
    logger.info("Shutting down application...")
    close_connector()
    # Close RAG pipeline if initialized
    try:
        from rag_pipeline import close_rag_pipeline
        close_rag_pipeline()
    except Exception:
        pass

@app.route('/api/rag-upload', methods=['POST'])
def rag_upload():
    try:
        if 'file' not in request.files:
            return jsonify({"error": "No file provided"}), 400
        
        file = request.files['file']
        if file.filename == '':
            return jsonify({"error": "No file selected"}), 400
        
        if not allowed_file(file.filename):
            return jsonify({"error": "Only PDF files are allowed"}), 400
        
        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(filepath)
        
        pipeline = get_rag_pipeline()
        result = pipeline.ingest_pdf(filepath)
        if os.path.exists(filepath):
            os.remove(filepath)
        document_id = result.get("filename", filename)
        chunk_count = result.get("chunks_stored", 0)

        return jsonify({
            "status": "success",
            "document_id": document_id,
            "chunk_count": chunk_count
        }), 200
        
    except Exception as e:
        logger.error(f"RAG upload error: {str(e)}")
        return jsonify({"error": "Upload failed", "message": str(e)}), 500

@app.route('/api/rag-chat', methods=['POST'])
def rag_chat():
    try:
        data = request.get_json() or {}
        question = data.get('question', '').strip()
        filename = data.get('filename')  # Optional: search within specific document
        
        if not question:
            return jsonify({"error": "Question is required"}), 400
        
        pipeline = get_rag_pipeline()
        result = pipeline.answer_question(question=question, filename=filename)

        return jsonify(result), 200
        
    except Exception as e:
        logger.error(f"RAG chat error: {str(e)}")
        return jsonify({"error": "Chat failed", "message": str(e)}), 500

@app.route('/api/rag-documents', methods=['GET'])
def rag_documents():
    """List all processed documents."""
    try:
        pipeline = get_rag_pipeline()
        documents = pipeline.list_documents()
        return jsonify({"documents": documents}), 200
    except Exception as e:
        logger.error(f"List documents error: {str(e)}")
        return jsonify({"error": "Failed to list documents", "message": str(e)}), 500

@app.route('/api/rag-delete', methods=['DELETE'])
def rag_delete():
    """Delete a document and its chunks."""
    try:
        data = request.get_json() or {}
        filename = data.get('filename')
        
        if not filename:
            return jsonify({"error": "Filename is required"}), 400
        
        pipeline = get_rag_pipeline()
        success = pipeline.delete_document(filename)

        if success:
            return jsonify({"status": "success", "message": f"Document {filename} deleted"}), 200
        else:
            return jsonify({"error": "Failed to delete document"}), 500
            
    except Exception as e:
        logger.error(f"Delete document error: {str(e)}")
        return jsonify({"error": "Delete failed", "message": str(e)}), 500

@app.route('/api/jd-match', methods=['POST'])
def jd_match_standalone():
    """
    Match a job description against already-extracted resume skills.
    Accepts { jdText, resumeSkills: [{name,domain,confidence}] }.
    Returns { requiredSkills, matchedSkills, missingSkills, matchScore }.
    """
    try:
        payload = request.get_json() or {}
        jd_text = (payload.get('jdText') or '').strip()
        resume_skills = payload.get('resumeSkills') or []

        if not jd_text:
            return jsonify({"error": "jdText is required"}), 400

        # Extract skills from JD text using key word matching (lightweight, no model load)
        jd_lower = jd_text.lower()

        # Build flat keyword → domain map from SkillValidator domains
        flat_map: Dict[str, str] = {}
        try:
            validator = get_validator()
            kw_domains = validator.skill_domains
        except Exception:
            kw_domains = {
                'Programming': ['python','java','javascript','c++','ruby','go','rust','typescript','php','swift'],
                'Data Science': ['machine learning','deep learning','data analysis','statistics','pandas','numpy','scikit-learn','pytorch','tensorflow'],
                'Cloud': ['aws','azure','gcp','google cloud','kubernetes','docker'],
                'Database': ['sql','postgresql','mysql','mongodb','redis','elasticsearch'],
                'DevOps': ['ci/cd','jenkins','gitlab','github actions','terraform','ansible'],
                'Frontend': ['react','vue','angular','html','css','javascript'],
                'Backend': ['api','rest','graphql','microservices','node.js','django','flask'],
            }

        for domain, keywords in kw_domains.items():
            for kw in keywords:
                flat_map[kw.lower()] = domain

        required: List[Dict[str, Any]] = []
        seen_required = set()
        for kw, domain in flat_map.items():
            if kw in jd_lower and kw not in seen_required:
                seen_required.add(kw)
                required.append({"name": kw.title(), "domain": domain})

        # Compare against resume skills
        resume_set = {_normalize_skill_name(s.get('name','')) for s in resume_skills}

        matched = []
        missing = []
        for req in required:
            norm = _normalize_skill_name(req['name'])
            if norm in resume_set or any(norm in r or r in norm for r in resume_set):
                matched.append(req)
            else:
                missing.append(req)

        match_score = round(len(matched) / max(len(required), 1) * 100, 1)

        return jsonify({
            "requiredSkills": required,
            "matchedSkills": matched,
            "missingSkills": missing,
            "matchScore": match_score
        }), 200

    except Exception as e:
        logger.error(f"JD match error: {e}")
        return jsonify({"error": "JD match failed", "message": str(e)}), 500


# ============================================================================
# RAG Pipeline Endpoints (Hallucination-Safe)
# ============================================================================

@app.route('/api/rag/ingest', methods=['POST'])
def rag_pipeline_ingest():
    """
    Ingest a PDF into the RAG pipeline:
    PDF → parse → chunk → embed → store in Neo4j.
    Chunks stored as :RagDocument → :RagChunk with vector embeddings.
    """
    try:
        if 'file' not in request.files:
            return jsonify({"error": "No file provided"}), 400

        file = request.files['file']
        if file.filename == '' or not allowed_file(file.filename):
            return jsonify({"error": "Invalid file. Only PDF/JSON allowed."}), 400

        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(filepath)

        try:
            pipeline = get_rag_pipeline()
            result = pipeline.ingest_pdf(filepath)
            return jsonify(result), 200
        finally:
            if os.path.exists(filepath):
                try:
                    os.remove(filepath)
                except Exception:
                    pass

    except Exception as e:
        logger.error(f"RAG ingest error: {e}")
        return jsonify({"error": "RAG ingest failed", "message": str(e)}), 500


@app.route('/api/rag/ask', methods=['POST'])
def rag_pipeline_ask():
    """
    Ask a question using the hallucination-safe RAG pipeline.
    Retrieves relevant chunks via vector + keyword hybrid search,
    generates grounded answer, and validates for hallucinations.

    Body: { question, filename (optional), top_k (optional), mode (optional) }
    Modes: classic | graphrag | hierarchical
    """
    try:
        data = request.get_json() or {}
        question = (data.get('question') or '').strip()
        filename = data.get('filename')
        top_k = int(data.get('top_k', 8))
        mode = data.get('mode', 'classic')

        if not question:
            return jsonify({"error": "Question is required"}), 400

        if mode not in ("classic", "graphrag", "hierarchical"):
            mode = "classic"

        pipeline = get_rag_pipeline()
        result = pipeline.answer_question(
            question=question,
            filename=filename,
            top_k=top_k,
            mode=mode,
        )
        return jsonify(result), 200

    except Exception as e:
        logger.error(f"RAG ask error: {e}")
        return jsonify({"error": "RAG question failed", "message": str(e)}), 500


@app.route('/api/rag/retrieve', methods=['POST'])
def rag_pipeline_retrieve():
    """
    Retrieve relevant chunks without LLM answering.
    Useful for debugging retrieval quality or building custom prompts.

    Body: { question, filename (optional), top_k (optional) }
    """
    try:
        data = request.get_json() or {}
        question = (data.get('question') or '').strip()
        filename = data.get('filename')
        top_k = int(data.get('top_k', 8))

        if not question:
            return jsonify({"error": "Question is required"}), 400

        pipeline = get_rag_pipeline()
        chunks = pipeline.retrieve(
            question=question,
            filename=filename,
            top_k=top_k,
        )

        return jsonify({
            "chunks": [
                {
                    "chunk_id": c["chunk_id"],
                    "text": c["text"],
                    "section": c.get("section"),
                    "page": c.get("page"),
                    "similarity_score": c.get("similarity_score", 0.0),
                    "filename": c.get("filename"),
                }
                for c in chunks
            ],
            "total": len(chunks),
        }), 200

    except Exception as e:
        logger.error(f"RAG retrieve error: {e}")
        return jsonify({"error": "Retrieval failed", "message": str(e)}), 500


@app.route('/api/rag/extract-skills', methods=['POST'])
def rag_extract_skills():
    """
    Extract grounded skills from a previously-ingested PDF via RAG.
    Skills are extracted ONLY from chunk evidence—no hallucination.

    Body: { filename }
    Returns structured skills compatible with the existing graph builder.
    """
    try:
        data = request.get_json() or {}
        filename = data.get('filename', '').strip()

        if not filename:
            return jsonify({"error": "filename is required"}), 400

        pipeline = get_rag_pipeline()
        extractor = get_rag_skill_extractor()

        # Get all chunks for this document
        with pipeline._driver.session() as session:
            result = session.run(
                """
                MATCH (d:RagDocument {filename: $filename})-[:HAS_CHUNK]->(c:RagChunk)
                RETURN c.chunk_id AS chunk_id,
                       c.text AS text,
                       c.section AS section,
                       c.page AS page,
                       c.chunk_index AS chunk_index,
                       c.filename AS filename
                ORDER BY c.chunk_index ASC
                """,
                filename=filename,
            )
            chunks = [dict(r) for r in result]

        if not chunks:
            return jsonify({
                "error": "Document not found or has no chunks",
                "filename": filename,
            }), 404

        # Extract skills from chunks
        detailed_skills = extractor.extract_skills_from_chunks(chunks)
        graph_skills = extractor.format_for_graph_builder(detailed_skills)

        return jsonify({
            "filename": filename,
            "skills": detailed_skills,
            "graph_skills": graph_skills,
            "total_skills": len(detailed_skills),
            "total_chunks": len(chunks),
        }), 200

    except Exception as e:
        logger.error(f"RAG skill extraction error: {e}")
        return jsonify({"error": "Skill extraction failed", "message": str(e)}), 500


@app.route('/api/rag/ingest-and-extract', methods=['POST'])
def rag_ingest_and_extract():
    """
    Full pipeline: Upload PDF → ingest → chunk → embed → extract grounded skills.
    Returns skills in the format expected by the existing graph builder.
    No graph rendering—only validated skill lists and document summaries.
    """
    try:
        if 'file' not in request.files:
            return jsonify({"error": "No file provided"}), 400

        file = request.files['file']
        if file.filename == '' or not allowed_file(file.filename):
            return jsonify({"error": "Invalid file"}), 400

        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(filepath)

        try:
            # Step 1: Ingest PDF into RAG pipeline
            pipeline = get_rag_pipeline()
            ingest_result = pipeline.ingest_pdf(filepath)

            if ingest_result.get("status") != "success":
                return jsonify(ingest_result), 400

            # Step 2: Get chunks
            with pipeline._driver.session() as session:
                result = session.run(
                    """
                    MATCH (d:RagDocument {filename: $filename})-[:HAS_CHUNK]->(c:RagChunk)
                    RETURN c.chunk_id AS chunk_id,
                           c.text AS text,
                           c.section AS section,
                           c.page AS page,
                           c.chunk_index AS chunk_index,
                           c.filename AS filename
                    ORDER BY c.chunk_index ASC
                    """,
                    filename=ingest_result["filename"],
                )
                chunks = [dict(r) for r in result]

            # Step 3: Extract grounded skills
            extractor = get_rag_skill_extractor()
            detailed_skills = extractor.extract_skills_from_chunks(chunks)
            graph_skills = extractor.format_for_graph_builder(detailed_skills)

            # Step 4: Build graph-compatible output (NO rendering)
            nodes = []
            for i, skill in enumerate(graph_skills):
                nodes.append({
                    "id": f"rag_{i}",
                    "label": skill['name'],
                    "type": "skill",
                    "domain": skill['domain'],
                    "confidence": float(skill['confidence']),
                    "detectionMethod": skill['detection_method'],
                    "evidence": skill.get('evidence', []),
                    "sectionEvidence": skill.get('sectionEvidence', []),
                    "graphMetrics": {"centrality": 0.5, "clustering": 0.5, "pageRank": 0.5},
                    "roleRelevance": 0.5,
                })

            # Compute domain statistics
            domain_map: Dict[str, Dict[str, Any]] = {}
            for skill in graph_skills:
                d = skill['domain']
                if d not in domain_map:
                    domain_map[d] = {"name": d, "skillCount": 0, "totalConfidence": 0}
                domain_map[d]["skillCount"] += 1
                domain_map[d]["totalConfidence"] += skill['confidence']

            domains = [
                {
                    "name": d["name"],
                    "skillCount": d["skillCount"],
                    "avgConfidence": d["totalConfidence"] / d["skillCount"],
                }
                for d in domain_map.values()
            ]

            profile_summary = _summarize_shape_profile(graph_skills)
            depth_score = profile_summary['depth'] * 10
            breadth_score = profile_summary['breadth']

            metrics = {
                "depthScore": float(round(depth_score, 1)),
                "breadthScore": int(breadth_score),
                "classification": profile_summary['classification'],
                "resumeScore": profile_summary['resumeScore'],
                "domainStats": [{"domain": d['name'], "confidence": float(d['avgConfidence'])} for d in domains],
                "shapeVector": profile_summary['shapeVector'],
                "dominantDomains": profile_summary['dominantDomains'],
            }

            candidate_name = request.form.get(
                'candidate_name',
                filename.replace('.pdf', '').replace('_', ' ').title()
            )

            return jsonify({
                "nodes": nodes,
                "edges": [],
                "domains": domains,
                "metrics": metrics,
                "analysis": {
                    "shape": profile_summary['classification'],
                    "skillHighlights": profile_summary['topSkills'],
                    "missingSkills": profile_summary['missingSkills'],
                    "role": profile_summary['bestRole'],
                    "specialization": profile_summary['specialization'],
                    "confidence": profile_summary['confidence'],
                    "roleConfidence": profile_summary['roleConfidence'],
                },
                "metadata": {
                    "filename": filename,
                    "candidateName": candidate_name,
                    "processedAt": datetime.now().isoformat(),
                    "ragMode": True,
                    "chunkCount": len(chunks),
                    "embeddingVersion": ingest_result.get("embedding_version"),
                    "profileSummary": profile_summary,
                },
                "rag_details": {
                    "total_skills": len(detailed_skills),
                    "total_chunks": len(chunks),
                    "sections": ingest_result.get("sections", []),
                    "detailed_skills": detailed_skills,
                },
            }), 200

        finally:
            if os.path.exists(filepath):
                try:
                    os.remove(filepath)
                except Exception:
                    pass

    except Exception as e:
        logger.error(f"RAG ingest-and-extract error: {e}")
        return jsonify({"error": "Pipeline failed", "message": str(e)}), 500


@app.route('/api/rag/jd-match', methods=['POST'])
def rag_jd_match():
    """
    Match a job description against a previously-ingested resume using RAG.
    Retrieves relevant resume chunks via vector search, extracts skills
    from both JD and chunks, and computes match analysis.

    Body: { filename, job_description }
    """
    try:
        data = request.get_json() or {}
        filename = (data.get('filename') or '').strip()
        jd_text = (data.get('job_description') or '').strip()

        if not filename or not jd_text:
            return jsonify({"error": "filename and job_description are required"}), 400

        from rag_skill_extractor import match_jd_against_resume
        result = match_jd_against_resume(filename, jd_text)
        return jsonify(result), 200

    except Exception as e:
        logger.error(f"RAG JD match error: {e}")
        return jsonify({"error": "JD match failed", "message": str(e)}), 500


@app.route('/api/rag/documents', methods=['GET'])
def rag_pipeline_documents():
    """List all documents ingested via the RAG pipeline."""
    try:
        pipeline = get_rag_pipeline()
        docs = pipeline.list_documents()
        return jsonify({"documents": docs}), 200
    except Exception as e:
        logger.error(f"RAG documents error: {e}")
        return jsonify({"error": "Failed to list documents", "message": str(e)}), 500


@app.route('/api/rag/documents/<path:filename>/sections', methods=['GET'])
def rag_pipeline_sections(filename: str):
    """Get sections for a specific RAG document."""
    try:
        pipeline = get_rag_pipeline()
        sections = pipeline.get_document_sections(filename)
        return jsonify({"filename": filename, "sections": sections}), 200
    except Exception as e:
        logger.error(f"RAG sections error: {e}")
        return jsonify({"error": "Failed to get sections", "message": str(e)}), 500


@app.route('/api/rag/documents/<path:filename>', methods=['DELETE'])
def rag_pipeline_delete_doc(filename: str):
    """Delete a document and all associated chunks/sections from RAG pipeline."""
    try:
        pipeline = get_rag_pipeline()
        success = pipeline.delete_document(filename)
        if success:
            return jsonify({"status": "success", "message": f"Document '{filename}' deleted"}), 200
        return jsonify({"error": "Failed to delete document"}), 500
    except Exception as e:
        logger.error(f"RAG delete error: {e}")
        return jsonify({"error": "Delete failed", "message": str(e)}), 500


if __name__ == '__main__':
    debug = os.getenv("FLASK_DEBUG", "True").lower() == "true"
    port = int(os.getenv("FLASK_PORT", 5001))
    logger.info("="*60)
    logger.info(f"Starting Flask API on 127.0.0.1:{port} (debug={debug})")
    logger.info(f"Frontend should connect to: http://localhost:3000")
    logger.info("="*60)
    try:
        app.run(host='127.0.0.1', port=port, debug=debug, use_reloader=False)
    finally:
        shutdown_handler()
