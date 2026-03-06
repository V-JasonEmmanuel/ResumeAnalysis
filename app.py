import streamlit as st
import PyPDF2
import re
import numpy as np
from collections import defaultdict
import networkx as nx
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import os
from dotenv import load_dotenv
import json
import hashlib
from datetime import datetime
import pandas as pd
import tempfile

# Try to import optional heavy dependencies
try:
    from sentence_transformers import SentenceTransformer
    SENTENCE_TRANSFORMERS_AVAILABLE = True
except (ImportError, MemoryError) as e:
    SENTENCE_TRANSFORMERS_AVAILABLE = False
    st.warning(f"⚠️ Running without sentence-transformers (embeddings disabled): {str(e)[:100]}")

try:
    from neo4j import GraphDatabase
    NEO4J_AVAILABLE = True
except (ImportError, MemoryError) as e:
    NEO4J_AVAILABLE = False
    st.warning(f"⚠️ Running without Neo4j support: {str(e)[:100]}")

try:
    from pyvis.network import Network
    PYVIS_AVAILABLE = True
except (ImportError, MemoryError) as e:
    PYVIS_AVAILABLE = False

# Load environment variables
load_dotenv()
HF_TOKEN = os.getenv('HUGGINGFACE_TOKEN')
NEO4J_URI = os.getenv('NEO4J_URI', 'bolt://localhost:7687')
NEO4J_USER = os.getenv('NEO4J_USER', 'neo4j')
NEO4J_PASSWORD = os.getenv('NEO4J_PASSWORD', 'password')

# Skill Ontology
SKILL_ONTOLOGY = {
    "Machine Learning": ["machine learning", "supervised learning", "unsupervised learning", 
                        "deep learning", "neural networks", "tensorflow", "pytorch", "scikit-learn", 
                        "xgboost", "random forest", "gradient boosting", "feature engineering", 
                        "model training", "hyperparameter tuning"],
    "Deep Learning": ["deep learning", "cnn", "rnn", "lstm", "gru", "transformer", 
                     "attention mechanism", "bert", "gpt", "resnet", "vgg", "gan", "vae", 
                     "autoencoder", "keras", "pytorch"],
    "NLP": ["nlp", "natural language processing", "text mining", "sentiment analysis", 
           "named entity recognition", "ner", "topic modeling", "word embeddings", 
           "word2vec", "glove", "text classification", "language models", "tokenization", "parsing"],
    "Computer Vision": ["computer vision", "image processing", "object detection", 
                       "image classification", "segmentation", "yolo", "rcnn", "opencv", 
                       "image recognition", "face detection", "ocr"],
    "Data Science": ["data science", "data analysis", "statistical analysis", 
                    "hypothesis testing", "regression", "classification", "clustering", 
                    "dimensionality reduction", "pca", "exploratory data analysis", "data visualization"],
    "Data Engineering": ["data engineering", "etl", "data pipeline", "apache spark", "hadoop", 
                        "kafka", "airflow", "data warehouse", "data lake", "sql", 
                        "data modeling", "data quality"],
    "Cloud Computing": ["aws", "azure", "gcp", "cloud computing", "ec2", "s3", "lambda", 
                       "kubernetes", "docker", "serverless", "cloud architecture", 
                       "iaas", "paas", "saas"],
    "Backend Development": ["backend", "api development", "rest api", "graphql", 
                           "microservices", "node.js", "python", "java", "django", 
                           "flask", "spring boot", "express", "c#", ".net", "asp.net"],
    "Frontend Development": ["frontend", "react", "vue", "angular", "javascript", 
                            "typescript", "html", "css", "responsive design", 
                            "ui/ux", "webpack", "web development"],
    "DevOps": ["devops", "ci/cd", "jenkins", "gitlab", "github actions", 
              "infrastructure as code", "terraform", "ansible", "monitoring", 
              "logging", "deployment"],
    "Databases": ["sql", "nosql", "postgresql", "mysql", "mongodb", "redis", 
                 "elasticsearch", "database design", "query optimization", "indexing", "sql server"],
    "Security": ["security", "cybersecurity", "encryption", "authentication", 
                "authorization", "penetration testing", "vulnerability assessment", 
                "secure coding", "owasp"],
    "Big Data": ["big data", "spark", "hadoop", "hive", "presto", "distributed computing", 
                "mapreduce", "data processing", "batch processing", "stream processing"],
    "Leadership": ["leadership", "team management", "project management", "agile", 
                  "scrum", "mentoring", "stakeholder management", "communication"],
    "MLOps": ["mlops", "model deployment", "model monitoring", "mlflow", "kubeflow", 
             "model versioning", "feature store", "model serving"]
}

# Role Definitions
ROLE_DEFINITIONS = {
    "Backend Developer": {
        "core_skills": ["python", "api development", "rest api", "databases", "sql"],
        "breadth_domains": ["Data Engineering", "DevOps", "Cloud Computing", "Security"]
    },
    "Full-Stack Developer": {
        "core_skills": ["react", "node.js", "api development", "databases", "javascript"],
        "breadth_domains": ["Frontend Development", "Backend Development", "DevOps", "Cloud Computing"]
    },
    ".NET Developer": {
        "core_skills": ["c#", ".net", "asp.net", "sql server", "azure"],
        "breadth_domains": ["Backend Development", "Cloud Computing", "Databases", "DevOps"]
    },
    "AI Engineer": {
        "core_skills": ["machine learning", "deep learning", "pytorch", "tensorflow", "python"],
        "breadth_domains": ["MLOps", "Data Engineering", "Cloud Computing", "Big Data"]
    },
    "Data Scientist": {
        "core_skills": ["data science", "machine learning", "statistical analysis", "python", "data visualization"],
        "breadth_domains": ["Data Engineering", "Big Data", "Machine Learning", "NLP"]
    },
    "DevOps Engineer": {
        "core_skills": ["devops", "ci/cd", "kubernetes", "docker", "terraform"],
        "breadth_domains": ["Cloud Computing", "Backend Development", "Security", "Databases"]
    },
    "Cloud Engineer": {
        "core_skills": ["aws", "azure", "cloud computing", "kubernetes", "terraform"],
        "breadth_domains": ["DevOps", "Backend Development", "Security", "Data Engineering"]
    }
}

class Neo4jManager:
    """Manages Neo4j connections and graph operations"""
    
    def __init__(self, uri, user, password):
        if not NEO4J_AVAILABLE:
            self.driver = None
            self.connected = False
            return
            
        try:
            self.driver = GraphDatabase.driver(uri, auth=(user, password))
            self.connected = True
        except Exception as e:
            st.warning(f"Neo4j not available: {str(e)}. Running in local-only mode.")
            self.driver = None
            self.connected = False
        
    def close(self):
        if self.driver:
            self.driver.close()
    
    def verify_connection(self):
        """Test Neo4j connection"""
        if not self.connected:
            return False
        try:
            with self.driver.session() as session:
                result = session.run("RETURN 1 AS test")
                return result.single()["test"] == 1
        except Exception as e:
            st.error(f"Neo4j connection failed: {str(e)}")
            return False
    
    def initialize_schema(self):
        """Initialize Neo4j schema and constraints"""
        if not self.connected:
            return False
        
        queries = [
            "CREATE CONSTRAINT resume_id IF NOT EXISTS FOR (r:Resume) REQUIRE r.id IS UNIQUE",
            "CREATE CONSTRAINT skill_name IF NOT EXISTS FOR (s:Skill) REQUIRE s.name IS UNIQUE",
            "CREATE CONSTRAINT domain_name IF NOT EXISTS FOR (d:Domain) REQUIRE d.name IS UNIQUE",
            "CREATE CONSTRAINT role_name IF NOT EXISTS FOR (r:Role) REQUIRE r.name IS UNIQUE",
        ]
        
        try:
            with self.driver.session() as session:
                for query in queries:
                    session.run(query)
                
                # Initialize domains
                for domain_name in SKILL_ONTOLOGY.keys():
                    session.run("""
                        MERGE (d:Domain {name: $domain_name})
                    """, domain_name=domain_name)
                
                # Initialize roles
                for role_name, role_def in ROLE_DEFINITIONS.items():
                    session.run("""
                        MERGE (r:Role {name: $role_name})
                        SET r.core_skills = $core_skills,
                            r.breadth_domains = $breadth_domains
                    """, role_name=role_name, 
                         core_skills=role_def["core_skills"],
                         breadth_domains=role_def["breadth_domains"])
                
                return True
        except Exception as e:
            st.error(f"Schema initialization failed: {str(e)}")
            return False
    
    def create_resume_graph(self, resume_id, resume_name, extracted_skills, 
                           embeddings_dict, validation_scores):
        """Create or update resume graph in Neo4j"""
        if not self.connected:
            return False
        
        try:
            with self.driver.session() as session:
                # Create/Update Resume node
                session.run("""
                    MERGE (r:Resume {id: $resume_id})
                    SET r.name = $resume_name,
                        r.upload_date = datetime(),
                        r.total_skills = $total_skills
                """, resume_id=resume_id, resume_name=resume_name, 
                     total_skills=sum(len(skills) for skills in extracted_skills.values()))
                
                # Create skills and relationships
                for category, skills in extracted_skills.items():
                    for skill in skills:
                        # Normalize skill name
                        skill_normalized = skill.lower().strip()
                        confidence = validation_scores.get(skill, 0.5)
                        embedding = embeddings_dict.get(skill, [])
                        
                        # Create Skill node
                        session.run("""
                            MERGE (s:Skill {name: $skill_name})
                            SET s.normalized_name = $normalized,
                                s.embedding = $embedding
                        """, skill_name=skill, normalized=skill_normalized,
                             embedding=embedding.tolist() if isinstance(embedding, np.ndarray) else embedding)
                        
                        # Link Resume -> Skill
                        session.run("""
                            MATCH (r:Resume {id: $resume_id})
                            MATCH (s:Skill {name: $skill_name})
                            MERGE (r)-[m:MENTIONS]->(s)
                            SET m.confidence = $confidence
                        """, resume_id=resume_id, skill_name=skill, confidence=float(confidence))
                        
                        # Link Skill -> Domain
                        session.run("""
                            MATCH (s:Skill {name: $skill_name})
                            MATCH (d:Domain {name: $domain_name})
                            MERGE (s)-[:BELONGS_TO]->(d)
                        """, skill_name=skill, domain_name=category)
                        
                        # Link Skill -> Roles (if relevant)
                        for role_name, role_def in ROLE_DEFINITIONS.items():
                            if skill_normalized in [s.lower() for s in role_def["core_skills"]]:
                                session.run("""
                                    MATCH (s:Skill {name: $skill_name})
                                    MATCH (r:Role {name: $role_name})
                                    MERGE (s)-[:RELEVANT_FOR {type: 'core'}]->(r)
                                """, skill_name=skill, role_name=role_name)
                
                return True
        except Exception as e:
            st.error(f"Graph creation failed: {str(e)}")
            return False
    
    def create_similarity_edges(self, embeddings_dict, threshold=0.6):
        """Create semantic similarity edges between skills"""
        if not self.connected:
            return False
        
        try:
            skills = list(embeddings_dict.keys())
            embeddings = [embeddings_dict[s] for s in skills]
            
            with self.driver.session() as session:
                for i in range(len(skills)):
                    for j in range(i+1, len(skills)):
                        sim = cosine_similarity(embeddings[i], embeddings[j])
                        
                        if sim >= threshold:
                            session.run("""
                                MATCH (s1:Skill {name: $skill1})
                                MATCH (s2:Skill {name: $skill2})
                                MERGE (s1)-[r:SEMANTICALLY_SIMILAR]-(s2)
                                SET r.weight = $weight
                            """, skill1=skills[i], skill2=skills[j], weight=float(sim))
                
                return True
        except Exception as e:
            st.error(f"Similarity edge creation failed: {str(e)}")
            return False
    
    def query_resume_skills(self, resume_id):
        """Query all skills for a resume from Neo4j"""
        if not self.connected:
            return None
        
        try:
            with self.driver.session() as session:
                result = session.run("""
                    MATCH (r:Resume {id: $resume_id})-[m:MENTIONS]->(s:Skill)-[:BELONGS_TO]->(d:Domain)
                    RETURN s.name AS skill, d.name AS domain, m.confidence AS confidence
                    ORDER BY d.name, s.name
                """, resume_id=resume_id)
                
                return [dict(record) for record in result]
        except Exception as e:
            st.error(f"Query failed: {str(e)}")
            return None
    
    def get_neo4j_graph_data(self, resume_id):
        """Get graph data for visualization"""
        if not self.connected:
            return None, None
        
        try:
            with self.driver.session() as session:
                # Get nodes
                nodes_result = session.run("""
                    MATCH (r:Resume {id: $resume_id})-[:MENTIONS]->(s:Skill)-[:BELONGS_TO]->(d:Domain)
                    RETURN DISTINCT 
                        r.id AS id, 'Resume' AS label, r.name AS name, 'Resume' AS type
                    UNION
                    MATCH (r:Resume {id: $resume_id})-[:MENTIONS]->(s:Skill)
                    RETURN DISTINCT 
                        s.name AS id, 'Skill' AS label, s.name AS name, 'Skill' AS type
                    UNION
                    MATCH (r:Resume {id: $resume_id})-[:MENTIONS]->(s:Skill)-[:BELONGS_TO]->(d:Domain)
                    RETURN DISTINCT 
                        d.name AS id, 'Domain' AS label, d.name AS name, 'Domain' AS type
                """, resume_id=resume_id)
                
                nodes = [dict(record) for record in nodes_result]
                
                # Get edges
                edges_result = session.run("""
                    MATCH (r:Resume {id: $resume_id})-[m:MENTIONS]->(s:Skill)
                    RETURN r.id AS source, s.name AS target, 'MENTIONS' AS type, m.confidence AS weight
                    UNION
                    MATCH (r:Resume {id: $resume_id})-[:MENTIONS]->(s:Skill)-[b:BELONGS_TO]->(d:Domain)
                    RETURN s.name AS source, d.name AS target, 'BELONGS_TO' AS type, 1.0 AS weight
                    UNION
                    MATCH (r:Resume {id: $resume_id})-[:MENTIONS]->(s1:Skill)-[sim:SEMANTICALLY_SIMILAR]-(s2:Skill)
                    WHERE (r)-[:MENTIONS]->(s2)
                    RETURN s1.name AS source, s2.name AS target, 'SIMILAR' AS type, sim.weight AS weight
                """, resume_id=resume_id)
                
                edges = [dict(record) for record in edges_result]
                
                return nodes, edges
        except Exception as e:
            st.error(f"Graph data retrieval failed: {str(e)}")
            return None, None
    
    def execute_custom_query(self, query, params=None):
        """Execute custom Cypher query"""
        if not self.connected:
            return None
        
        try:
            with self.driver.session() as session:
                result = session.run(query, params or {})
                return [dict(record) for record in result]
        except Exception as e:
            st.error(f"Query execution failed: {str(e)}")
            return None

@st.cache_resource
def load_hf_model():
    """Load HuggingFace embedding model"""
    if not SENTENCE_TRANSFORMERS_AVAILABLE:
        return None
        
    try:
        if HF_TOKEN and HF_TOKEN.strip():
            model = SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2', 
                                       use_auth_token=HF_TOKEN)
        else:
            model = SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2')
        return model
    except Exception as e:
        st.error(f"Failed to load HuggingFace model: {str(e)}")
        st.info("Continuing with local RAG only.")
        return None

@st.cache_resource
def get_neo4j_manager():
    """Get Neo4j manager instance"""
    manager = Neo4jManager(NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD)
    if manager.connected:
        manager.initialize_schema()
    return manager

def generate_resume_id(file_name):
    """Generate unique resume ID"""
    timestamp = datetime.now().isoformat()
    return hashlib.md5(f"{file_name}_{timestamp}".encode()).hexdigest()

def extract_text_from_pdf(pdf_file):
    """Extract text from PDF using PyPDF2"""
    try:
        pdf_reader = PyPDF2.PdfReader(pdf_file)
        text = ""
        for page in pdf_reader.pages:
            text += page.extract_text() + "\n"
        
        if len(text.strip()) < 50:
            raise ValueError("Extracted text too short.")
        
        return text
    except Exception as e:
        raise Exception(f"PDF parsing failed: {str(e)}")

def extract_skills_rag(text):
    """Local RAG: Extract skills using keyword matching"""
    text_lower = text.lower()
    extracted_skills = {}
    all_matches = set()
    
    for category, keywords in SKILL_ONTOLOGY.items():
        matched = []
        for keyword in keywords:
            pattern = r'\b' + re.escape(keyword) + r'\b'
            if re.search(pattern, text_lower):
                matched.append(keyword)
                all_matches.add(keyword)
        
        if matched:
            extracted_skills[category] = matched
    
    return extracted_skills, list(all_matches)

def validate_with_hf_embeddings(resume_text, extracted_skills, model):
    """HuggingFace RAG: Validate extracted skills using semantic embeddings"""
    if not model:
        return None
    
    try:
        all_skills = []
        for skills_list in extracted_skills.values():
            all_skills.extend(skills_list)
        
        if not all_skills:
            return None
        
        sentences = [s.strip() for s in resume_text.split('.') if len(s.strip()) > 10]
        if not sentences:
            sentences = [resume_text]
        
        skill_embeddings = model.encode(all_skills)
        sentence_embeddings = model.encode(sentences)
        
        validation_scores = {}
        validated_skills = []
        low_confidence_skills = []
        
        for i, skill in enumerate(all_skills):
            similarities = []
            for sent_emb in sentence_embeddings:
                sim = np.dot(skill_embeddings[i], sent_emb) / (
                    np.linalg.norm(skill_embeddings[i]) * np.linalg.norm(sent_emb)
                )
                similarities.append(sim)
            
            max_similarity = max(similarities)
            validation_scores[skill] = float(max_similarity)
            
            if max_similarity >= 0.3:
                validated_skills.append(skill)
            else:
                low_confidence_skills.append((skill, max_similarity))
        
        avg_confidence = np.mean(list(validation_scores.values()))
        
        return {
            'validation_scores': validation_scores,
            'confidence': float(avg_confidence),
            'validated_skills': validated_skills,
            'low_confidence_skills': sorted(low_confidence_skills, key=lambda x: x[1]),
            'embeddings': {skill: emb for skill, emb in zip(all_skills, skill_embeddings)}
        }
        
    except Exception as e:
        st.error(f"HuggingFace validation error: {str(e)}")
        return None

def compute_embeddings(skills, hf_model=None):
    """Compute embeddings using HuggingFace model or fallback"""
    if hf_model:
        try:
            return hf_model.encode(skills)
        except:
            pass
    
    vocab = list(set([word for skill in skills for word in skill.lower().split()]))
    embeddings = []
    
    for skill in skills:
        words = skill.lower().split()
        embedding = [1 if word in words else 0 for word in vocab]
        embeddings.append(embedding)
    
    return np.array(embeddings)

def cosine_similarity(vec1, vec2):
    """Calculate cosine similarity"""
    vec1 = np.array(vec1)
    vec2 = np.array(vec2)
    
    dot_product = np.dot(vec1, vec2)
    norm1 = np.linalg.norm(vec1)
    norm2 = np.linalg.norm(vec2)
    
    if norm1 == 0 or norm2 == 0:
        return 0
    
    return dot_product / (norm1 * norm2)

def compute_tshaped_metrics_from_graph(G, extracted_skills, all_skills):
    """
    Calculate T-shaped metrics using graph topology
    Depth = centrality concentration in dominant cluster
    Breadth = domain diversity
    """
    if not all_skills or len(G.nodes()) == 0:
        return {
            'depth': 0, 'breadth': 0, 't_score': 0, 
            'dominant_domain': 'None', 'category_distribution': {},
            'centrality_depth': 0, 'domain_coverage': 0
        }
    
    # Compute centrality scores
    try:
        centrality = nx.degree_centrality(G)
        betweenness = nx.betweenness_centrality(G)
    except:
        centrality = {node: 0 for node in G.nodes()}
        betweenness = {node: 0 for node in G.nodes()}
    
    # Group skills by domain
    node_to_skill = {i: skill for i, skill in enumerate(all_skills)}
    skill_to_domain = {}
    for domain, skills in extracted_skills.items():
        for skill in skills:
            skill_to_domain[skill] = domain
    
    domain_centrality = defaultdict(list)
    for node, skill in node_to_skill.items():
        domain = skill_to_domain.get(skill, 'Other')
        if node in centrality:
            domain_centrality[domain].append(centrality[node])
    
    # Calculate depth: concentration in dominant domain
    domain_avg_centrality = {
        domain: np.mean(cents) for domain, cents in domain_centrality.items()
    }
    
    if domain_avg_centrality:
        dominant_domain = max(domain_avg_centrality, key=domain_avg_centrality.get)
        max_centrality = domain_avg_centrality[dominant_domain]
        total_centrality = sum(domain_avg_centrality.values())
        depth = max_centrality / total_centrality if total_centrality > 0 else 0
    else:
        dominant_domain = 'None'
        depth = 0
    
    # Calculate breadth: domain diversity
    num_domains = len(extracted_skills)
    total_domains = len(SKILL_ONTOLOGY)
    breadth = num_domains / total_domains
    
    # T-Score: weighted combination
    t_score = 0.6 * depth + 0.4 * breadth
    
    category_distribution = {cat: len(skills) for cat, skills in extracted_skills.items()}
    
    return {
        'depth': round(depth, 2),
        'breadth': round(breadth, 2),
        't_score': round(t_score, 2),
        'dominant_domain': dominant_domain,
        'category_distribution': category_distribution,
        'centrality_depth': round(depth, 2),
        'domain_coverage': num_domains
    }

def build_semantic_graph(all_skills, embeddings, threshold=0.3):
    """Build semantic similarity graph using NetworkX"""
    G = nx.Graph()
    
    skill_categories = {}
    for skill in all_skills:
        for category, keywords in SKILL_ONTOLOGY.items():
            if any(kw in skill.lower() for kw in keywords):
                skill_categories[skill] = category
                break
        if skill not in skill_categories:
            skill_categories[skill] = 'Other'
    
    for i, skill in enumerate(all_skills):
        G.add_node(i, label=skill, category=skill_categories[skill])
    
    for i in range(len(embeddings)):
        similarities = []
        for j in range(len(embeddings)):
            if i != j:
                sim = cosine_similarity(embeddings[i], embeddings[j])
                if sim >= threshold:
                    similarities.append((j, sim))
        
        similarities.sort(key=lambda x: x[1], reverse=True)
        for j, sim in similarities[:3]:
            if not G.has_edge(i, j):
                G.add_edge(i, j, weight=sim)
    
    return G, skill_categories

def generate_conclusion(metrics, total_skills, role_fit=None):
    """Generate analytical conclusion"""
    depth = metrics['depth']
    breadth = metrics['breadth']
    t_score = metrics['t_score']
    dominant_domain = metrics['dominant_domain']
    
    if depth > 0.6 and breadth < 0.3:
        profile = 'I-shaped (Deep Specialist)'
        recommendation = 'Strong specialization in a narrow domain. Consider expanding breadth for cross-functional opportunities.'
    elif depth > 0.4 and breadth > 0.4:
        profile = 'T-shaped (Specialist with Breadth)'
        recommendation = 'Excellent balance of deep expertise and cross-domain knowledge. Well-suited for technical leadership roles.'
    elif breadth > 0.5 and depth < 0.4:
        profile = 'Dash-shaped (Generalist)'
        recommendation = 'Broad coverage across domains. Consider deepening expertise in core areas for senior technical positions.'
    else:
        profile = 'Emerging Professional'
        recommendation = 'Profile is still developing. Focus on building depth in a core area while exploring adjacent domains.'
    
    analysis = (f"The candidate demonstrates {'strong' if depth >= 0.5 else 'moderate'} "
               f"specialization (depth: {int(depth * 100)}%) in {dominant_domain}, "
               f"supported by {'substantial' if breadth >= 0.4 else 'limited'} "
               f"interdisciplinary breadth (breadth: {int(breadth * 100)}%) across "
               f"{len(metrics['category_distribution'])} technical domains. "
               f"T-Score of {int(t_score * 100)}% indicates a {profile.lower()} profile.")
    
    if role_fit:
        analysis += f"\n\nBest role fit: {role_fit['role']} (match score: {role_fit['score']:.1f}%)"
    
    return {
        'profile': profile,
        'analysis': analysis,
        'recommendation': recommendation,
        'total_skills': total_skills
    }

def plot_semantic_graph(G, skill_categories):
    """Create semantic graph visualization - Conference Quality"""
    if len(G.nodes()) == 0:
        return None
    
    # Better layout with more spacing
    pos = nx.spring_layout(G, k=3, iterations=100, seed=42)
    
    # Professional color palette
    category_colors = {
        'Machine Learning': '#E63946',      # Red
        'Deep Learning': '#457B9D',         # Blue
        'NLP': '#2A9D8F',                   # Teal
        'Computer Vision': '#F4A261',       # Orange
        'Data Science': '#9B5DE5',          # Purple
        'Cloud Computing': '#00BBF9',       # Sky Blue
        'Backend Development': '#264653',   # Dark Blue
        'Frontend Development': '#E76F51',  # Coral
        'DevOps': '#8D99AE',               # Gray Blue
        'Databases': '#06FFA5',            # Cyan
        'Security': '#C1121F',             # Dark Red
        'Big Data': '#6A4C93',             # Deep Purple
        'Data Engineering': '#1B998B',     # Green
        'Leadership': '#FF6B35',           # Orange Red
        'MLOps': '#4361EE',                # Electric Blue
        'Other': '#ADB5BD'                 # Gray
    }
    
    # Create edges with gradient transparency
    edge_traces = []
    for edge in G.edges(data=True):
        x0, y0 = pos[edge[0]]
        x1, y1 = pos[edge[1]]
        weight = edge[2].get('weight', 0.5)
        
        # Thicker edges for stronger connections
        edge_trace = go.Scatter(
            x=[x0, x1, None],
            y=[y0, y1, None],
            mode='lines',
            line=dict(
                width=weight * 5,
                color=f'rgba(100, 100, 100, {weight * 0.6})'
            ),
            hoverinfo='text',
            hovertext=f'Similarity: {weight:.2f}',
            showlegend=False
        )
        edge_traces.append(edge_trace)
    
    # Create node traces by category with enhanced styling
    node_traces = []
    
    for category in sorted(set(skill_categories.values())):
        nodes_in_category = [node for node, data in G.nodes(data=True) 
                            if data.get('category') == category]
        
        if not nodes_in_category:
            continue
        
        node_x = [pos[node][0] for node in nodes_in_category]
        node_y = [pos[node][1] for node in nodes_in_category]
        node_labels = [G.nodes[node]['label'] for node in nodes_in_category]
        
        # Size based on degree (connectivity)
        node_sizes = [20 + G.degree(node) * 3 for node in nodes_in_category]
        
        # Create detailed hover text
        hover_texts = []
        for node in nodes_in_category:
            degree = G.degree(node)
            label = G.nodes[node]['label']
            hover_text = f"<b>{label}</b><br>Category: {category}<br>Connections: {degree}"
            hover_texts.append(hover_text)
        
        node_trace = go.Scatter(
            x=node_x, 
            y=node_y,
            mode='markers',
            name=category,
            hoverinfo='text',
            hovertext=hover_texts,
            marker=dict(
                size=node_sizes,
                color=category_colors.get(category, '#7f8c8d'),
                line=dict(width=3, color='white'),
                symbol='circle',
                opacity=0.9
            ),
            showlegend=True
        )
        node_traces.append(node_trace)
    
    # Create figure
    fig = go.Figure(data=edge_traces + node_traces)
    
    # Add skill labels as annotations
    annotations = []
    for node in G.nodes():
        x, y = pos[node]
        label = G.nodes[node]['label']
        # Show label for central nodes
        if G.degree(node) > 1:
            display_label = label if len(label) <= 15 else label[:12] + "..."
            annotations.append(
                dict(
                    x=x, y=y,
                    text=display_label,
                    showarrow=False,
                    font=dict(size=9, color='black', family='Arial'),
                    yshift=12,
                    bgcolor='rgba(255, 255, 255, 0.7)',
                    borderpad=1
                )
            )
    
    fig.update_layout(annotations=annotations)
    
    # Professional layout
    fig.update_layout(
        title=dict(
            text="Semantic Skill Similarity Network<br><sub>Edge thickness represents semantic similarity</sub>",
            font=dict(size=22, color='#2c3e50', family='Arial Black'),
            x=0.5,
            xanchor='center'
        ),
        showlegend=True,
        legend=dict(
            title=dict(text="Skill Domains", font=dict(size=14)),
            font=dict(size=11),
            orientation="v",
            yanchor="top",
            y=0.99,
            xanchor="right",
            x=0.99,
            bgcolor="rgba(255, 255, 255, 0.95)",
            bordercolor="gray",
            borderwidth=2
        ),
        hovermode='closest',
        margin=dict(b=40, l=20, r=20, t=100),
        xaxis=dict(showgrid=False, zeroline=False, showticklabels=False, showline=False),
        yaxis=dict(showgrid=False, zeroline=False, showticklabels=False, showline=False),
        height=800,
        plot_bgcolor='#f8f9fa',
        paper_bgcolor='white',
        font=dict(family='Arial, sans-serif')
    )
    
    # Add footer annotation
    fig.add_annotation(
        text="Node size indicates connectivity | Hover for details",
        xref="paper", yref="paper",
        x=0.5, y=-0.05,
        showarrow=False,
        font=dict(size=10, color='gray'),
        xanchor='center'
    )
    
    return fig

def plot_neo4j_graph(nodes, edges):
    """Create Neo4j graph visualization using PyVis"""
    if not PYVIS_AVAILABLE:
        st.info("PyVis not available. Install with: pip install pyvis")
        return None
        
    if not nodes or not edges:
        return None
    
    net = Network(height="600px", width="100%", bgcolor="#ffffff", font_color="black")
    net.barnes_hut()
    
    node_colors = {
        'Resume': '#e74c3c',
        'Skill': '#3498db',
        'Domain': '#2ecc71',
        'Role': '#f39c12'
    }
    
    for node in nodes:
        net.add_node(
            node['id'],
            label=node['name'],
            color=node_colors.get(node['type'], '#95a5a6'),
            title=f"{node['type']}: {node['name']}",
            size=25 if node['type'] == 'Resume' else 15
        )
    
    for edge in edges:
        net.add_edge(
            edge['source'],
            edge['target'],
            title=f"{edge['type']} (weight: {edge['weight']:.2f})",
            width=edge['weight'] * 3,
            color='#95a5a6' if edge['type'] != 'SIMILAR' else '#e67e22'
        )
    
    try:
        # Save to a unique temp file
        import time
        temp_filename = f"neo4j_graph_{int(time.time())}.html"
        temp_path = os.path.join(tempfile.gettempdir(), temp_filename)
        
        net.save_graph(temp_path)
        
        # Read the content
        with open(temp_path, 'r', encoding='utf-8') as f:
            html_content = f.read()
        
        # Try to delete, but don't fail if we can't
        try:
            os.unlink(temp_path)
        except:
            pass  # File will be cleaned up by OS eventually
            
        return html_content
    except Exception as e:
        st.error(f"Graph rendering failed: {str(e)}")
        return None

def plot_neo4j_graph_plotly(nodes, edges):
    """Create Neo4j graph visualization using Plotly (no temp files) - Conference Quality"""
    if not nodes or not edges:
        return None
    
    try:
        # Build NetworkX graph from Neo4j data
        G = nx.Graph()
        
        # Add nodes with attributes
        for node in nodes:
            G.add_node(node['id'], **node)
        
        # Add edges with weights
        for edge in edges:
            G.add_edge(edge['source'], edge['target'], **edge)
        
        # Calculate better layout with more space
        pos = nx.spring_layout(G, k=2.5, iterations=100, seed=42)
        
        # Professional color scheme
        node_colors = {
            'Resume': '#FF6B6B',      # Coral red
            'Skill': '#4ECDC4',       # Turquoise
            'Domain': '#95E1D3',      # Mint green
            'Role': '#FFD93D'         # Golden yellow
        }
        
        edge_colors = {
            'MENTIONS': 'rgba(150, 150, 150, 0.4)',
            'BELONGS_TO': 'rgba(100, 181, 246, 0.5)',
            'SIMILAR': 'rgba(255, 152, 0, 0.6)',
            'RELEVANT_FOR': 'rgba(156, 39, 176, 0.5)'
        }
        
        # Create edge traces with different styles per type
        edge_traces = []
        edge_annotations = []
        
        for edge in G.edges(data=True):
            x0, y0 = pos[edge[0]]
            x1, y1 = pos[edge[1]]
            edge_type = edge[2].get('type', 'RELATED')
            weight = edge[2].get('weight', 0.5)
            
            # Edge line
            edge_trace = go.Scatter(
                x=[x0, x1, None],
                y=[y0, y1, None],
                mode='lines',
                line=dict(
                    width=weight * 4,
                    color=edge_colors.get(edge_type, 'rgba(150, 150, 150, 0.3)')
                ),
                hoverinfo='text',
                hovertext=f"{edge_type}<br>Weight: {weight:.2f}",
                showlegend=False
            )
            edge_traces.append(edge_trace)
            
            # Add edge label for important connections
            if weight > 0.5:
                mid_x = (x0 + x1) / 2
                mid_y = (y0 + y1) / 2
                edge_annotations.append(
                    dict(
                        x=mid_x, y=mid_y,
                        text=edge_type,
                        showarrow=False,
                        font=dict(size=8, color='gray'),
                        bgcolor='rgba(255, 255, 255, 0.7)'
                    )
                )
        
        # Create node traces by type with enhanced styling
        node_traces = []
        node_annotations = []
        
        for node_type in sorted(set(node['type'] for node in nodes)):
            nodes_of_type = [n for n in nodes if n['type'] == node_type]
            
            node_x = [pos[n['id']][0] for n in nodes_of_type]
            node_y = [pos[n['id']][1] for n in nodes_of_type]
            node_names = [n['name'] for n in nodes_of_type]
            
            # Calculate node sizes based on connectivity
            node_sizes = []
            for n in nodes_of_type:
                degree = G.degree(n['id'])
                if n['type'] == 'Resume':
                    size = 50
                elif n['type'] == 'Domain':
                    size = 35
                else:
                    size = 25 + (degree * 2)
                node_sizes.append(size)
            
            # Create hover text with more information
            hover_texts = []
            for n in nodes_of_type:
                degree = G.degree(n['id'])
                hover_text = f"<b>{n['name']}</b><br>Type: {n['type']}<br>Connections: {degree}"
                hover_texts.append(hover_text)
            
            node_trace = go.Scatter(
                x=node_x,
                y=node_y,
                mode='markers',
                name=node_type,
                hoverinfo='text',
                hovertext=hover_texts,
                marker=dict(
                    size=node_sizes,
                    color=node_colors.get(node_type, '#95a5a6'),
                    line=dict(width=3, color='white'),
                    symbol='circle',
                    opacity=0.9
                ),
                showlegend=True
            )
            node_traces.append(node_trace)
            
            # Add text annotations for nodes
            for x, y, name in zip(node_x, node_y, node_names):
                # Truncate long names
                display_name = name if len(name) <= 20 else name[:17] + "..."
                node_annotations.append(
                    dict(
                        x=x, y=y,
                        text=display_name,
                        showarrow=False,
                        font=dict(size=11, color='black', family='Arial Black'),
                        yshift=15,
                        bgcolor='rgba(255, 255, 255, 0.8)',
                        borderpad=2
                    )
                )
        
        # Create figure with professional styling
        fig = go.Figure(data=edge_traces + node_traces)
        
        # Add all annotations
        fig.update_layout(
            annotations=node_annotations + edge_annotations
        )
        
        # Professional layout for research presentation
        fig.update_layout(
            title=dict(
                text="Knowledge Graph: Resume-Skill-Domain Relationships",
                font=dict(size=24, color='#2c3e50', family='Arial Black'),
                x=0.5,
                xanchor='center'
            ),
            showlegend=True,
            legend=dict(
                title=dict(text="Node Types", font=dict(size=14, family='Arial')),
                font=dict(size=12),
                orientation="v",
                yanchor="top",
                y=0.99,
                xanchor="right",
                x=0.99,
                bgcolor="rgba(255, 255, 255, 0.95)",
                bordercolor="gray",
                borderwidth=2
            ),
            hovermode='closest',
            margin=dict(b=20, l=20, r=20, t=80),
            xaxis=dict(
                showgrid=False, 
                zeroline=False, 
                showticklabels=False,
                showline=False
            ),
            yaxis=dict(
                showgrid=False, 
                zeroline=False, 
                showticklabels=False,
                showline=False
            ),
            height=800,
            plot_bgcolor='#f8f9fa',
            paper_bgcolor='white',
            font=dict(family='Arial, sans-serif')
        )
        
        # Add watermark/attribution
        fig.add_annotation(
            text="T-Shaped Skill Analysis Platform | Graph-Native RAG System",
            xref="paper", yref="paper",
            x=0.5, y=-0.05,
            showarrow=False,
            font=dict(size=10, color='gray'),
            xanchor='center'
        )
        
        return fig
        
    except Exception as e:
        st.error(f"Plotly graph rendering failed: {str(e)}")
        return None

def calculate_role_fit(extracted_skills, all_skills, embeddings_dict):
    """Calculate fit score for each predefined role"""
    role_scores = {}
    
    for role_name, role_def in ROLE_DEFINITIONS.items():
        core_skills_found = sum(
            1 for skill in all_skills 
            if skill.lower() in [s.lower() for s in role_def['core_skills']]
        )
        
        breadth_domains_found = sum(
            1 for domain in extracted_skills.keys()
            if domain in role_def['breadth_domains']
        )
        
        core_score = (core_skills_found / len(role_def['core_skills'])) * 100
        breadth_score = (breadth_domains_found / len(role_def['breadth_domains'])) * 100
        
        total_score = 0.7 * core_score + 0.3 * breadth_score
        
        role_scores[role_name] = {
            'score': total_score,
            'core_match': core_skills_found,
            'core_total': len(role_def['core_skills']),
            'breadth_match': breadth_domains_found,
            'breadth_total': len(role_def['breadth_domains'])
        }
    
    best_role = max(role_scores.items(), key=lambda x: x[1]['score'])
    
    return {
        'role': best_role[0],
        'score': best_role[1]['score'],
        'all_scores': role_scores
    }

def plot_embedding_heatmap(embeddings_dict, all_skills):
    """Create embedding similarity heatmap"""
    if not embeddings_dict or len(all_skills) < 2:
        return None
    
    embeddings = [embeddings_dict[skill] for skill in all_skills[:20]]  # Limit to 20 for readability
    skills_subset = all_skills[:20]
    
    similarity_matrix = np.zeros((len(embeddings), len(embeddings)))
    
    for i in range(len(embeddings)):
        for j in range(len(embeddings)):
            similarity_matrix[i][j] = cosine_similarity(embeddings[i], embeddings[j])
    
    fig = go.Figure(data=go.Heatmap(
        z=similarity_matrix,
        x=skills_subset,
        y=skills_subset,
        colorscale='Viridis',
        text=similarity_matrix,
        texttemplate='%{text:.2f}',
        textfont={"size": 8},
        colorbar=dict(title="Similarity")
    ))
    
    fig.update_layout(
        title="Skill Embedding Similarity Matrix (Top 20 Skills)",
        xaxis={'side': 'bottom'},
        height=600,
        margin=dict(l=150, r=50, t=50, b=150)
    )
    
    fig.update_xaxes(tickangle=45)
    
    return fig

def main():
    st.set_page_config(
        page_title="T-Shaped Skill Analyzer with Neo4j",
        layout="wide",
        initial_sidebar_state="expanded"
    )
    
    # Header
    st.title("🎯 T-Shaped Skill Analyzer")
    st.markdown("**Graph-Native RAG System**: Neo4j + NetworkX + HuggingFace Embeddings")
    
    # Sidebar
    with st.sidebar:
        st.header("System Configuration")
        
        # Neo4j Status
        neo4j_manager = get_neo4j_manager()
        if neo4j_manager.connected:
            st.success("✅ Neo4j Connected")
            if st.button("Test Neo4j Connection"):
                if neo4j_manager.verify_connection():
                    st.success("Connection verified!")
        else:
            st.warning("⚠️ Neo4j Offline (Local mode only)")
        
        # Model Status
        if 'hf_model' not in st.session_state:
            with st.spinner("Loading HuggingFace model..."):
                st.session_state['hf_model'] = load_hf_model()
        
        if st.session_state['hf_model']:
            st.success("✅ HuggingFace Model Loaded")
        else:
            st.warning("⚠️ Running without embeddings")
        
        st.divider()
        st.header("Navigation")
        page = st.radio(
            "Select Page",
            ["Resume Analysis", "Neo4j Query Interface", "Role Matching"]
        )
    
    st.divider()
    
    # === PAGE 1: RESUME ANALYSIS ===
    if page == "Resume Analysis":
        st.header("📄 Resume Upload & Analysis")
        
        uploaded_file = st.file_uploader(
            "Upload Resume (PDF)", 
            type=['pdf'],
            help="Upload a PDF resume for T-shaped skill analysis"
        )
        
        if uploaded_file:
            try:
                resume_text = extract_text_from_pdf(uploaded_file)
                resume_id = generate_resume_id(uploaded_file.name)
                st.success(f"✅ PDF loaded: {uploaded_file.name}")
                
                if st.button("🚀 Analyze Resume", type="primary"):
                    with st.spinner("Processing resume..."):
                        # Step 1: Local RAG extraction
                        extracted_skills, all_skills = extract_skills_rag(resume_text)
                        
                        if not all_skills:
                            st.error("❌ No technical skills found")
                            return
                        
                        st.success(f"✅ Extracted {len(all_skills)} skills via keyword matching")
                        
                        # Step 2: HuggingFace validation
                        validation_result = None
                        embeddings_dict = {}
                        
                        if st.session_state['hf_model']:
                            validation_result = validate_with_hf_embeddings(
                                resume_text, 
                                extracted_skills, 
                                st.session_state['hf_model']
                            )
                            
                            if validation_result:
                                embeddings_dict = validation_result['embeddings']
                                st.success(
                                    f"✅ Validated {len(validation_result['validated_skills'])}/{len(all_skills)} skills "
                                    f"(Avg confidence: {validation_result['confidence']*100:.1f}%)"
                                )
                        
                        # Step 3: Create Neo4j graph
                        if neo4j_manager.connected and validation_result:
                            validation_scores = validation_result['validation_scores']
                            neo4j_manager.create_resume_graph(
                                resume_id,
                                uploaded_file.name,
                                extracted_skills,
                                embeddings_dict,
                                validation_scores
                            )
                            neo4j_manager.create_similarity_edges(embeddings_dict, threshold=0.6)
                            st.success("✅ Neo4j graph created")
                        
                        # Step 4: Build NetworkX graph for analytics
                        embeddings = compute_embeddings(all_skills, st.session_state['hf_model'])
                        G, skill_categories = build_semantic_graph(all_skills, embeddings, threshold=0.3)
                        
                        # Step 5: Compute T-shaped metrics
                        metrics = compute_tshaped_metrics_from_graph(G, extracted_skills, all_skills)
                        
                        # Step 6: Role fit analysis
                        role_fit = calculate_role_fit(extracted_skills, all_skills, embeddings_dict)
                        
                        # Step 7: Generate conclusion
                        conclusion = generate_conclusion(metrics, len(all_skills), role_fit)
                        
                        # Store in session state
                        st.session_state['analysis_results'] = {
                            'resume_id': resume_id,
                            'resume_name': uploaded_file.name,
                            'extracted_skills': extracted_skills,
                            'all_skills': all_skills,
                            'validation_result': validation_result,
                            'embeddings_dict': embeddings_dict,
                            'G': G,
                            'skill_categories': skill_categories,
                            'metrics': metrics,
                            'role_fit': role_fit,
                            'conclusion': conclusion
                        }
                        
                        st.success("✅ Analysis complete!")
                        st.rerun()
                
                # Display results if available
                if 'analysis_results' in st.session_state:
                    results = st.session_state['analysis_results']
                    
                    st.divider()
                    
                    # === VALIDATION RESULTS ===
                    if results['validation_result']:
                        st.subheader("🔍 HuggingFace Validation Results")
                        
                        col1, col2, col3 = st.columns(3)
                        with col1:
                            st.metric("Total Skills", len(results['all_skills']))
                        with col2:
                            st.metric("Validated Skills", len(results['validation_result']['validated_skills']))
                        with col3:
                            st.metric("Avg Confidence", f"{results['validation_result']['confidence']*100:.1f}%")
                        
                        if results['validation_result']['low_confidence_skills']:
                            with st.expander("⚠️ Low Confidence Skills"):
                                for skill, score in results['validation_result']['low_confidence_skills'][:10]:
                                    st.write(f"- **{skill}** (confidence: {score*100:.1f}%)")
                        
                        st.divider()
                    
                    # === T-SHAPED METRICS ===
                    st.subheader("📊 T-Shaped Metrics")
                    
                    col1, col2, col3, col4 = st.columns(4)
                    
                    with col1:
                        st.metric("Depth", f"{int(results['metrics']['depth'] * 100)}%")
                        st.caption("Specialization level")
                    with col2:
                        st.metric("Breadth", f"{int(results['metrics']['breadth'] * 100)}%")
                        st.caption("Domain coverage")
                    with col3:
                        st.metric("T-Score", f"{int(results['metrics']['t_score'] * 100)}%")
                        st.caption("Overall profile")
                    with col4:
                        st.metric("Dominant Domain", results['metrics']['dominant_domain'])
                        st.caption("Primary expertise")
                    
                    st.divider()
                    
                    # === ROLE FIT ===
                    st.subheader("🎯 Best Role Match")
                    
                    col1, col2 = st.columns([2, 1])
                    
                    with col1:
                        st.info(f"**{results['role_fit']['role']}** - Match Score: {results['role_fit']['score']:.1f}%")
                        
                        role_data = results['role_fit']['all_scores'][results['role_fit']['role']]
                        st.write(f"Core Skills Match: {role_data['core_match']}/{role_data['core_total']}")
                        st.write(f"Breadth Domains Match: {role_data['breadth_match']}/{role_data['breadth_total']}")
                    
                    with col2:
                        st.write("**All Role Scores:**")
                        for role, data in sorted(
                            results['role_fit']['all_scores'].items(),
                            key=lambda x: x[1]['score'],
                            reverse=True
                        ):
                            st.write(f"- {role}: {data['score']:.1f}%")
                    
                    st.divider()
                    
                    # === EXTRACTED SKILLS ===
                    st.subheader("🔧 Extracted Skills by Domain")
                    
                    cols = st.columns(3)
                    for idx, (category, skills) in enumerate(results['extracted_skills'].items()):
                        with cols[idx % 3]:
                            st.markdown(f"**{category}**")
                            for skill in skills:
                                if results['validation_result'] and skill in results['validation_result']['validated_skills']:
                                    st.markdown(f"✅ {skill}")
                                else:
                                    st.markdown(f"- {skill}")
                    
                    st.divider()
                    
                    # === NEO4J GRAPH ===
                    if neo4j_manager.connected:
                        st.subheader("🕸️ Neo4j Knowledge Graph")
                        
                        nodes, edges = neo4j_manager.get_neo4j_graph_data(results['resume_id'])
                        
                        if nodes and edges:
                            # Use Plotly version (no temp file issues)
                            fig = plot_neo4j_graph_plotly(nodes, edges)
                            if fig:
                                st.plotly_chart(fig, use_container_width=True)
                                
                                # Add export options
                                col1, col2, col3 = st.columns(3)
                                with col1:
                                    st.download_button(
                                        label="📥 Download as PNG",
                                        data=fig.to_image(format="png", width=1920, height=1080, scale=2),
                                        file_name="neo4j_graph.png",
                                        mime="image/png"
                                    )
                                with col2:
                                    st.download_button(
                                        label="📥 Download as SVG",
                                        data=fig.to_image(format="svg", width=1920, height=1080),
                                        file_name="neo4j_graph.svg",
                                        mime="image/svg+xml"
                                    )
                                with col3:
                                    html_str = fig.to_html(include_plotlyjs='cdn')
                                    st.download_button(
                                        label="📥 Download as HTML",
                                        data=html_str,
                                        file_name="neo4j_graph.html",
                                        mime="text/html"
                                    )
                            else:
                                st.warning("Could not render graph")
                        else:
                            st.warning("No graph data available")
                        
                        st.divider()
                    
                    # === NETWORKX GRAPH ===
                    st.subheader("🔗 NetworkX Semantic Graph")
                    st.caption(f"Using {'HuggingFace embeddings' if st.session_state['hf_model'] else 'Bag-of-Words'}")
                    
                    # Graph statistics
                    with st.expander("📊 Graph Statistics & Metrics"):
                        col1, col2, col3, col4 = st.columns(4)
                        
                        with col1:
                            st.metric("Total Nodes", results['G'].number_of_nodes())
                            st.metric("Total Edges", results['G'].number_of_edges())
                        
                        with col2:
                            density = nx.density(results['G'])
                            st.metric("Graph Density", f"{density:.3f}")
                            avg_degree = sum(dict(results['G'].degree()).values()) / results['G'].number_of_nodes()
                            st.metric("Avg Degree", f"{avg_degree:.2f}")
                        
                        with col3:
                            try:
                                components = nx.number_connected_components(results['G'])
                                st.metric("Connected Components", components)
                                if components == 1:
                                    diameter = nx.diameter(results['G'])
                                    st.metric("Graph Diameter", diameter)
                            except:
                                st.metric("Connected Components", "N/A")
                        
                        with col4:
                            try:
                                clustering = nx.average_clustering(results['G'])
                                st.metric("Avg Clustering", f"{clustering:.3f}")
                            except:
                                st.metric("Avg Clustering", "N/A")
                        
                        # Most central skills
                        st.markdown("**🎯 Most Central Skills (by Degree Centrality):**")
                        try:
                            centrality = nx.degree_centrality(results['G'])
                            top_skills = sorted(centrality.items(), key=lambda x: x[1], reverse=True)[:5]
                            for idx, skill_id in top_skills:
                                skill_name = results['G'].nodes[idx]['label']
                                st.write(f"• **{skill_name}** (centrality: {skill_id:.3f})")
                        except:
                            st.write("Centrality analysis unavailable")
                    
                    fig = plot_semantic_graph(results['G'], results['skill_categories'])
                    if fig:
                        st.plotly_chart(fig, use_container_width=True)
                        
                        # Add export options
                        col1, col2, col3 = st.columns(3)
                        with col1:
                            st.download_button(
                                label="📥 Download as PNG",
                                data=fig.to_image(format="png", width=1920, height=1080, scale=2),
                                file_name="semantic_graph.png",
                                mime="image/png",
                                help="High-resolution PNG for presentations"
                            )
                        with col2:
                            st.download_button(
                                label="📥 Download as SVG",
                                data=fig.to_image(format="svg", width=1920, height=1080),
                                file_name="semantic_graph.svg",
                                mime="image/svg+xml",
                                help="Vector format for publications"
                            )
                        with col3:
                            html_str = fig.to_html(include_plotlyjs='cdn')
                            st.download_button(
                                label="📥 Download as HTML",
                                data=html_str,
                                file_name="semantic_graph.html",
                                mime="text/html",
                                help="Interactive HTML version"
                            )
                    
                    st.divider()
                    
                    # === EMBEDDING HEATMAP ===
                    if results['embeddings_dict']:
                        st.subheader("🌡️ Skill Similarity Heatmap")
                        
                        heatmap_fig = plot_embedding_heatmap(
                            results['embeddings_dict'],
                            results['all_skills']
                        )
                        if heatmap_fig:
                            st.plotly_chart(heatmap_fig, use_container_width=True)
                        
                        st.divider()
                    
                    # === CONCLUSION ===
                    st.subheader("📝 Analytical Conclusion")
                    
                    st.info(f"**Profile Classification**: {results['conclusion']['profile']}")
                    st.write(results['conclusion']['analysis'])
                    st.success(f"**Recommendation**: {results['conclusion']['recommendation']}")
            
            except Exception as e:
                st.error(f"Error: {str(e)}")
    
    # === PAGE 2: NEO4J QUERY INTERFACE ===
    elif page == "Neo4j Query Interface":
        st.header("💾 Neo4j Cypher Query Interface")
        
        if not neo4j_manager.connected:
            st.error("Neo4j is not connected. Please check your configuration.")
            return
        
        st.markdown("""
        Run custom Cypher queries to analyze the skill graph. Here are some example queries:
        """)
        
        example_queries = {
            "Find all resumes": """
                MATCH (r:Resume)
                RETURN r.id, r.name, r.total_skills
                ORDER BY r.upload_date DESC
                LIMIT 10
            """,
            "Find missing skills for Backend Developer": """
                MATCH (role:Role {name: "Backend Developer"})
                MATCH (s:Skill)-[:RELEVANT_FOR]->(role)
                WHERE NOT EXISTS {
                    MATCH (:Resume {id: $resume_id})-[:MENTIONS]->(s)
                }
                RETURN s.name AS missing_skill
                ORDER BY s.name
            """,
            "Rank resumes by role fit": """
                MATCH (r:Resume)-[:MENTIONS]->(s:Skill)-[:RELEVANT_FOR]->(:Role {name: $role_name})
                WITH r, COUNT(s) AS skill_count
                RETURN r.name AS resume, skill_count AS score
                ORDER BY score DESC
            """,
            "Find skill clusters": """
                MATCH (s1:Skill)-[sim:SEMANTICALLY_SIMILAR]-(s2:Skill)
                WHERE sim.weight > 0.7
                RETURN s1.name AS skill1, s2.name AS skill2, sim.weight AS similarity
                ORDER BY similarity DESC
                LIMIT 20
            """
        }
        
        selected_example = st.selectbox("Load Example Query", [""] + list(example_queries.keys()))
        
        if selected_example:
            default_query = example_queries[selected_example]
        else:
            default_query = "MATCH (n) RETURN n LIMIT 25"
        
        query = st.text_area("Cypher Query", value=default_query, height=150)
        
        col1, col2 = st.columns([1, 4])
        
        with col1:
            if st.button("Execute Query"):
                with st.spinner("Running query..."):
                    # Handle parameters
                    params = {}
                    if 'analysis_results' in st.session_state:
                        params['resume_id'] = st.session_state['analysis_results']['resume_id']
                    
                    if '$role_name' in query:
                        role_name = st.text_input("Role Name", value="Backend Developer")
                        params['role_name'] = role_name
                    
                    result = neo4j_manager.execute_custom_query(query, params)
                    
                    if result:
                        st.success(f"✅ Query returned {len(result)} results")
                        
                        df = pd.DataFrame(result)
                        st.dataframe(df, use_container_width=True)
                        
                        st.session_state['query_result'] = result
                    else:
                        st.warning("No results or query failed")
        
        with col2:
            if st.button("Clear Results"):
                if 'query_result' in st.session_state:
                    del st.session_state['query_result']
                st.rerun()
    
    # === PAGE 3: ROLE MATCHING ===
    elif page == "Role Matching":
        st.header("🎯 Job Description Role Matching")
        
        st.markdown("""
        Paste a job description below to find the best matching resumes from the Neo4j graph.
        """)
        
        job_description = st.text_area("Job Description", height=200, placeholder="Paste job description here...")
        
        if st.button("Find Matching Resumes") and job_description:
            with st.spinner("Analyzing job description..."):
                # Extract skills from JD
                jd_skills_dict, jd_skills = extract_skills_rag(job_description)
                
                st.success(f"✅ Extracted {len(jd_skills)} skills from job description")
                
                st.write("**Required Skills:**")
                for category, skills in jd_skills_dict.items():
                    st.write(f"- **{category}**: {', '.join(skills)}")
                
                st.divider()
                
                if neo4j_manager.connected:
                    st.subheader("📊 Matching Resumes")
                    
                    # Query Neo4j for matching resumes
                    match_query = """
                        MATCH (r:Resume)-[m:MENTIONS]->(s:Skill)
                        WHERE s.name IN $required_skills
                        WITH r, COUNT(DISTINCT s) AS matched_skills, AVG(m.confidence) AS avg_confidence
                        RETURN r.name AS resume, r.id AS resume_id, 
                               matched_skills, avg_confidence,
                               (matched_skills * 1.0 / $total_skills) AS match_percentage
                        ORDER BY matched_skills DESC, avg_confidence DESC
                        LIMIT 10
                    """
                    
                    results = neo4j_manager.execute_custom_query(
                        match_query,
                        {'required_skills': jd_skills, 'total_skills': len(jd_skills)}
                    )
                    
                    if results:
                        df = pd.DataFrame(results)
                        df['match_percentage'] = (df['match_percentage'] * 100).round(1)
                        df['avg_confidence'] = (df['avg_confidence'] * 100).round(1)
                        
                        st.dataframe(df, use_container_width=True)
                    else:
                        st.warning("No matching resumes found")
                else:
                    st.error("Neo4j not connected")

if __name__ == "__main__":
    main()