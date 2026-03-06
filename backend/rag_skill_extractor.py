"""
RAG-Grounded Skill Extractor
==============================
Extracts skills from resume text using ONLY retrieved chunk evidence.
Enforces strict grounding: no hallucinated, inferred, or assumed skills.

This module:
  - Extracts only explicitly stated skills from retrieved chunks
  - Normalizes skills to canonical forms
  - Rejects inferred or assumed skills
  - Outputs structured skill JSON: {skill, section, confidence}
  - Passes validated skills unchanged into the existing knowledge graph builder
  - Does NOT render graphs (graph construction handled by existing code)
"""

import os
import re
import json
import logging
from typing import List, Dict, Any, Optional, Set, Tuple

import numpy as np

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Canonical Skill Taxonomy
# ---------------------------------------------------------------------------
# Maps known skill variations to their canonical form and domain.
SKILL_CANONICAL = {
    # Programming Languages
    "python": ("Python", "Programming"),
    "python3": ("Python", "Programming"),
    "py": ("Python", "Programming"),
    "java": ("Java", "Programming"),
    "javascript": ("JavaScript", "Programming"),
    "js": ("JavaScript", "Programming"),
    "typescript": ("TypeScript", "Programming"),
    "ts": ("TypeScript", "Programming"),
    "c++": ("C++", "Programming"),
    "cpp": ("C++", "Programming"),
    "c#": ("C#", "Programming"),
    "csharp": ("C#", "Programming"),
    "go": ("Go", "Programming"),
    "golang": ("Go", "Programming"),
    "rust": ("Rust", "Programming"),
    "ruby": ("Ruby", "Programming"),
    "php": ("PHP", "Programming"),
    "swift": ("Swift", "Programming"),
    "kotlin": ("Kotlin", "Programming"),
    "scala": ("Scala", "Programming"),
    "r": ("R", "Programming"),
    "matlab": ("MATLAB", "Programming"),
    "bash": ("Bash", "Programming"),
    "shell": ("Shell Scripting", "Programming"),
    "perl": ("Perl", "Programming"),
    "lua": ("Lua", "Programming"),
    "dart": ("Dart", "Programming"),
    "sql": ("SQL", "Database"),
    "nosql": ("NoSQL", "Database"),

    # Data Science / ML
    "machine learning": ("Machine Learning", "Data Science"),
    "ml": ("Machine Learning", "Data Science"),
    "deep learning": ("Deep Learning", "Data Science"),
    "dl": ("Deep Learning", "Data Science"),
    "neural networks": ("Neural Networks", "Data Science"),
    "natural language processing": ("NLP", "Data Science"),
    "nlp": ("NLP", "Data Science"),
    "computer vision": ("Computer Vision", "Data Science"),
    "cv": ("Computer Vision", "Data Science"),
    "data analysis": ("Data Analysis", "Data Science"),
    "data visualization": ("Data Visualization", "Data Science"),
    "statistics": ("Statistics", "Data Science"),
    "pandas": ("Pandas", "Data Science"),
    "numpy": ("NumPy", "Data Science"),
    "scikit-learn": ("Scikit-learn", "Data Science"),
    "sklearn": ("Scikit-learn", "Data Science"),
    "pytorch": ("PyTorch", "Data Science"),
    "tensorflow": ("TensorFlow", "Data Science"),
    "keras": ("Keras", "Data Science"),
    "xgboost": ("XGBoost", "Data Science"),
    "lightgbm": ("LightGBM", "Data Science"),
    "huggingface": ("HuggingFace", "Data Science"),
    "transformers": ("Transformers", "Data Science"),
    "spacy": ("spaCy", "Data Science"),
    "opencv": ("OpenCV", "Data Science"),
    "matplotlib": ("Matplotlib", "Data Science"),
    "seaborn": ("Seaborn", "Data Science"),
    "plotly": ("Plotly", "Data Science"),

    # AI / LLM
    "large language models": ("LLM", "AI"),
    "llm": ("LLM", "AI"),
    "llms": ("LLM", "AI"),
    "gpt": ("GPT", "AI"),
    "chatgpt": ("ChatGPT", "AI"),
    "openai": ("OpenAI", "AI"),
    "langchain": ("LangChain", "AI"),
    "llamaindex": ("LlamaIndex", "AI"),
    "rag": ("RAG", "AI"),
    "retrieval augmented generation": ("RAG", "AI"),
    "prompt engineering": ("Prompt Engineering", "AI"),
    "fine-tuning": ("Fine-Tuning", "AI"),
    "vector search": ("Vector Search", "AI"),
    "embeddings": ("Embeddings", "AI"),
    "generative ai": ("Generative AI", "AI"),
    "gen ai": ("Generative AI", "AI"),
    "mlops": ("MLOps", "AI"),
    "feature engineering": ("Feature Engineering", "AI"),

    # Cloud
    "aws": ("AWS", "Cloud"),
    "amazon web services": ("AWS", "Cloud"),
    "azure": ("Azure", "Cloud"),
    "microsoft azure": ("Azure", "Cloud"),
    "gcp": ("GCP", "Cloud"),
    "google cloud": ("GCP", "Cloud"),
    "google cloud platform": ("GCP", "Cloud"),
    "cloud computing": ("Cloud Computing", "Cloud"),
    "serverless": ("Serverless", "Cloud"),
    "lambda": ("AWS Lambda", "Cloud"),
    "aws lambda": ("AWS Lambda", "Cloud"),
    "ec2": ("EC2", "Cloud"),
    "s3": ("S3", "Cloud"),
    "sagemaker": ("SageMaker", "Cloud"),
    "vertex ai": ("Vertex AI", "Cloud"),
    "bigquery": ("BigQuery", "Cloud"),
    "azure functions": ("Azure Functions", "Cloud"),
    "azure devops": ("Azure DevOps", "Cloud"),
    "firebase": ("Firebase", "Cloud"),
    "heroku": ("Heroku", "Cloud"),
    "digitalocean": ("DigitalOcean", "Cloud"),

    # DevOps
    "docker": ("Docker", "DevOps"),
    "kubernetes": ("Kubernetes", "DevOps"),
    "k8s": ("Kubernetes", "DevOps"),
    "terraform": ("Terraform", "DevOps"),
    "ansible": ("Ansible", "DevOps"),
    "puppet": ("Puppet", "DevOps"),
    "ci/cd": ("CI/CD", "DevOps"),
    "cicd": ("CI/CD", "DevOps"),
    "continuous integration": ("CI/CD", "DevOps"),
    "jenkins": ("Jenkins", "DevOps"),
    "github actions": ("GitHub Actions", "DevOps"),
    "gitlab ci": ("GitLab CI", "DevOps"),
    "circleci": ("CircleCI", "DevOps"),
    "git": ("Git", "DevOps"),
    "github": ("GitHub", "DevOps"),
    "gitlab": ("GitLab", "DevOps"),
    "bitbucket": ("Bitbucket", "DevOps"),
    "helm": ("Helm", "DevOps"),
    "prometheus": ("Prometheus", "DevOps"),
    "grafana": ("Grafana", "DevOps"),
    "nginx": ("Nginx", "DevOps"),
    "linux": ("Linux", "DevOps"),

    # Database
    "postgresql": ("PostgreSQL", "Database"),
    "postgres": ("PostgreSQL", "Database"),
    "mysql": ("MySQL", "Database"),
    "mongodb": ("MongoDB", "Database"),
    "mongo": ("MongoDB", "Database"),
    "redis": ("Redis", "Database"),
    "cassandra": ("Cassandra", "Database"),
    "neo4j": ("Neo4j", "Database"),
    "elasticsearch": ("Elasticsearch", "Database"),
    "dynamodb": ("DynamoDB", "Database"),
    "sqlite": ("SQLite", "Database"),
    "oracle": ("Oracle DB", "Database"),
    "snowflake": ("Snowflake", "Database"),
    "supabase": ("Supabase", "Database"),

    # Frontend
    "react": ("React", "Frontend"),
    "reactjs": ("React", "Frontend"),
    "react.js": ("React", "Frontend"),
    "vue": ("Vue.js", "Frontend"),
    "vuejs": ("Vue.js", "Frontend"),
    "vue.js": ("Vue.js", "Frontend"),
    "angular": ("Angular", "Frontend"),
    "angularjs": ("Angular", "Frontend"),
    "svelte": ("Svelte", "Frontend"),
    "next.js": ("Next.js", "Frontend"),
    "nextjs": ("Next.js", "Frontend"),
    "nuxt": ("Nuxt.js", "Frontend"),
    "html": ("HTML", "Frontend"),
    "html5": ("HTML", "Frontend"),
    "css": ("CSS", "Frontend"),
    "css3": ("CSS", "Frontend"),
    "sass": ("SASS", "Frontend"),
    "scss": ("SASS", "Frontend"),
    "tailwind": ("Tailwind CSS", "Frontend"),
    "tailwindcss": ("Tailwind CSS", "Frontend"),
    "bootstrap": ("Bootstrap", "Frontend"),
    "webpack": ("Webpack", "Frontend"),
    "vite": ("Vite", "Frontend"),
    "jquery": ("jQuery", "Frontend"),
    "redux": ("Redux", "Frontend"),
    "d3": ("D3.js", "Frontend"),
    "d3.js": ("D3.js", "Frontend"),
    "three.js": ("Three.js", "Frontend"),

    # Backend
    "node.js": ("Node.js", "Backend"),
    "nodejs": ("Node.js", "Backend"),
    "express": ("Express.js", "Backend"),
    "express.js": ("Express.js", "Backend"),
    "django": ("Django", "Backend"),
    "flask": ("Flask", "Backend"),
    "fastapi": ("FastAPI", "Backend"),
    "spring": ("Spring", "Backend"),
    "spring boot": ("Spring Boot", "Backend"),
    "rails": ("Ruby on Rails", "Backend"),
    "ruby on rails": ("Ruby on Rails", "Backend"),
    "laravel": ("Laravel", "Backend"),
    "asp.net": ("ASP.NET", "Backend"),
    "graphql": ("GraphQL", "Backend"),
    "rest": ("REST API", "Backend"),
    "rest api": ("REST API", "Backend"),
    "restful": ("REST API", "Backend"),
    "api development": ("API Development", "Backend"),
    "microservices": ("Microservices", "Backend"),
    "grpc": ("gRPC", "Backend"),
    "rabbitmq": ("RabbitMQ", "Backend"),
    "kafka": ("Apache Kafka", "Backend"),
    "apache kafka": ("Apache Kafka", "Backend"),
    "celery": ("Celery", "Backend"),

    # Testing
    "unit testing": ("Unit Testing", "Testing"),
    "pytest": ("Pytest", "Testing"),
    "jest": ("Jest", "Testing"),
    "selenium": ("Selenium", "Testing"),
    "cypress": ("Cypress", "Testing"),
    "tdd": ("TDD", "Testing"),
    "test driven development": ("TDD", "Testing"),

    # Management / Soft Skills
    "agile": ("Agile", "Management"),
    "scrum": ("Scrum", "Management"),
    "kanban": ("Kanban", "Management"),
    "project management": ("Project Management", "Management"),
    "jira": ("Jira", "Management"),
    "confluence": ("Confluence", "Management"),
    "leadership": ("Leadership", "Management"),
    "team management": ("Team Management", "Management"),
    "stakeholder management": ("Stakeholder Management", "Management"),

    # Security
    "cybersecurity": ("Cybersecurity", "Security"),
    "penetration testing": ("Penetration Testing", "Security"),
    "oauth": ("OAuth", "Security"),
    "jwt": ("JWT", "Security"),
    "encryption": ("Encryption", "Security"),
    "ssl/tls": ("SSL/TLS", "Security"),

    # Data Engineering
    "apache spark": ("Apache Spark", "Data Engineering"),
    "spark": ("Apache Spark", "Data Engineering"),
    "airflow": ("Apache Airflow", "Data Engineering"),
    "apache airflow": ("Apache Airflow", "Data Engineering"),
    "etl": ("ETL", "Data Engineering"),
    "data pipeline": ("Data Pipeline", "Data Engineering"),
    "data warehousing": ("Data Warehousing", "Data Engineering"),
    "data modeling": ("Data Modeling", "Data Engineering"),
    "dbt": ("dbt", "Data Engineering"),
    "hadoop": ("Hadoop", "Data Engineering"),

    # Mobile
    "react native": ("React Native", "Mobile"),
    "flutter": ("Flutter", "Mobile"),
    "ios": ("iOS", "Mobile"),
    "android": ("Android", "Mobile"),
    "swiftui": ("SwiftUI", "Mobile"),
    "jetpack compose": ("Jetpack Compose", "Mobile"),

    # Design
    "figma": ("Figma", "Design"),
    "adobe xd": ("Adobe XD", "Design"),
    "ui/ux": ("UI/UX", "Design"),
    "ui design": ("UI/UX", "Design"),
    "ux design": ("UI/UX", "Design"),
    "user experience": ("UI/UX", "Design"),
}


# Non-skill terms to filter out (organizations, common words, etc.)
NON_SKILL_PATTERNS = [
    r"university", r"college", r"institute", r"school", r"academy",
    r"inc\.", r"llc", r"corp", r"limited", r"technologies\b",
    r"solutions\b", r"services\b", r"consulting\b",
    r"january|february|march|april|may|june|july|august|september|october|november|december",
    r"\d{4}", r"present", r"current",
    r"responsible for", r"worked on", r"experience in",
]


# ============================================================================
# RAG Skill Extractor
# ============================================================================

class RAGSkillExtractor:
    """
    Extracts structured skills from resume chunks with strict grounding.
    Every extracted skill must trace back to a specific chunk.
    """

    def __init__(self, embedder=None):
        """
        Initialize with optional sentence-transformer embedder for
        additional semantic validation.
        """
        self.embedder = embedder

        # Try to load sentence transformer if not provided
        if self.embedder is None:
            try:
                from sentence_transformers import SentenceTransformer
                self.embedder = SentenceTransformer('all-MiniLM-L6-v2')
                logger.info("RAGSkillExtractor: loaded sentence-transformer")
            except Exception:
                logger.info("RAGSkillExtractor: running without sentence-transformer")

    def extract_skills_from_chunks(
        self,
        chunks: List[Dict[str, Any]],
        confidence_floor: float = 0.4,
    ) -> List[Dict[str, Any]]:
        """
        Extract skills that are EXPLICITLY stated in provided chunks.
        Returns list of:
          {
            "skill": "Python",
            "domain": "Programming",
            "section": "Projects",
            "confidence": 0.87,
            "evidence": "...snippet...",
            "chunk_id": "...",
            "detection_method": "rag_grounded"
          }
        """
        all_skills: Dict[str, Dict[str, Any]] = {}

        for chunk in chunks:
            chunk_text = chunk.get("text", "")
            section = chunk.get("section", "Unknown")
            chunk_id = chunk.get("chunk_id", "")

            if not chunk_text.strip():
                continue

            # Method 1: Canonical keyword matching
            found = self._match_canonical_skills(chunk_text, section, chunk_id)

            # Method 2: Pattern-based extraction (technical terms)
            found.extend(self._extract_technical_patterns(chunk_text, section, chunk_id))

            for skill_entry in found:
                key = skill_entry["skill"].lower()
                if key in all_skills:
                    existing = all_skills[key]
                    # Merge: keep highest confidence, accumulate evidence
                    if skill_entry["confidence"] > existing["confidence"]:
                        existing["confidence"] = skill_entry["confidence"]
                    existing.setdefault("evidence_list", [existing.get("evidence", "")])
                    existing["evidence_list"].append(skill_entry["evidence"])
                    existing.setdefault("chunk_ids", [existing.get("chunk_id", "")])
                    if skill_entry["chunk_id"] not in existing["chunk_ids"]:
                        existing["chunk_ids"].append(skill_entry["chunk_id"])
                    existing["frequency"] = existing.get("frequency", 1) + 1
                    # Boost confidence slightly for repeated mentions
                    existing["confidence"] = min(0.99, existing["confidence"] + 0.03)
                else:
                    skill_entry["frequency"] = 1
                    all_skills[key] = skill_entry

        # Filter by confidence floor
        results = [
            s for s in all_skills.values()
            if s["confidence"] >= confidence_floor
        ]

        # Semantic validation if embedder available
        if self.embedder and chunks:
            results = self._validate_with_embeddings(results, chunks)

        # Sort by confidence descending
        results.sort(key=lambda x: x["confidence"], reverse=True)

        logger.info(f"RAG Skill Extractor: found {len(results)} grounded skills")
        return results

    def _match_canonical_skills(
        self,
        text: str,
        section: str,
        chunk_id: str,
    ) -> List[Dict[str, Any]]:
        """Match text against canonical skill taxonomy."""
        found = []
        text_lower = text.lower()

        for alias, (canonical, domain) in SKILL_CANONICAL.items():
            # Word boundary matching
            escaped = re.escape(alias)
            pattern = rf'\b{escaped}\b'
            matches = list(re.finditer(pattern, text_lower, re.IGNORECASE))

            if matches:
                # Extract evidence snippet
                match = matches[0]
                start = max(0, match.start() - 60)
                end = min(len(text), match.end() + 60)
                evidence = text[start:end].strip()

                # Calculate confidence based on context
                confidence = self._calculate_skill_confidence(
                    alias, text_lower, section, len(matches)
                )

                found.append({
                    "skill": canonical,
                    "domain": domain,
                    "section": section,
                    "confidence": confidence,
                    "evidence": evidence,
                    "chunk_id": chunk_id,
                    "detection_method": "rag_canonical_match",
                })

        return found

    def _extract_technical_patterns(
        self,
        text: str,
        section: str,
        chunk_id: str,
    ) -> List[Dict[str, Any]]:
        """
        Extract technical terms using patterns for skills not in the canonical list.
        Only extracts terms that appear in list-like contexts or after skill-section headings.
        """
        found = []

        # Only extract from sections likely to contain skill lists
        skill_sections = {"skills", "technical skills", "core competencies",
                         "proficiencies", "technologies", "tools"}
        is_skill_section = section.lower().strip() in skill_sections

        if not is_skill_section:
            return found

        # Pattern: comma/pipe/bullet separated lists
        list_items = re.split(r'[,|•·▪■]\s*', text)
        for item in list_items:
            clean = item.strip().rstrip(".")
            if not clean or len(clean) < 2 or len(clean) > 40:
                continue
            # Skip if it matches non-skill patterns
            if self._is_non_skill(clean):
                continue

            # Check if it's a known canonical skill (already handled)
            if clean.lower() in SKILL_CANONICAL:
                continue

            # Accept short technical-looking terms from skill sections
            if re.match(r'^[A-Za-z0-9+#./\- ]{2,35}$', clean):
                canonical = clean.strip().title()
                domain = self._infer_domain(clean)
                found.append({
                    "skill": canonical,
                    "domain": domain,
                    "section": section,
                    "confidence": 0.55,  # Lower confidence for pattern-extracted
                    "evidence": clean,
                    "chunk_id": chunk_id,
                    "detection_method": "rag_pattern_extraction",
                })

        return found

    def _calculate_skill_confidence(
        self,
        skill_alias: str,
        text_lower: str,
        section: str,
        frequency: int,
    ) -> float:
        """
        Calculate confidence for a skill mention.
        Factors: section relevance, frequency, context quality.
        """
        base = 0.6

        # Section boost
        section_lower = section.lower()
        if any(s in section_lower for s in ["skills", "competencies", "proficiencies"]):
            base += 0.15
        elif any(s in section_lower for s in ["projects", "experience", "work"]):
            base += 0.10
        elif any(s in section_lower for s in ["education", "certifications"]):
            base += 0.05

        # Frequency boost
        freq_boost = min(frequency * 0.05, 0.15)
        base += freq_boost

        # Context quality: skill appears near action verbs or descriptive context
        context_words = ["developed", "built", "implemented", "designed", "managed",
                        "utilized", "proficient", "experienced", "expertise", "worked with",
                        "skilled in", "knowledge of", "familiar with", "certified"]
        context_boost = 0.0
        for cw in context_words:
            if cw in text_lower:
                # Check proximity to skill mention
                skill_idx = text_lower.find(skill_alias)
                cw_idx = text_lower.find(cw)
                if skill_idx >= 0 and cw_idx >= 0 and abs(skill_idx - cw_idx) < 200:
                    context_boost = max(context_boost, 0.08)

        base += context_boost
        return round(min(0.99, base), 3)

    def _is_non_skill(self, text: str) -> bool:
        """Check if text matches known non-skill patterns."""
        text_lower = text.lower()
        for pattern in NON_SKILL_PATTERNS:
            if re.search(pattern, text_lower, re.IGNORECASE):
                return True
        return False

    def _infer_domain(self, skill_text: str) -> str:
        """Infer domain for an unknown skill based on keyword heuristics."""
        sl = skill_text.lower()
        if any(k in sl for k in ["api", "server", "backend", "service"]):
            return "Backend"
        if any(k in sl for k in ["ui", "frontend", "css", "html", "component"]):
            return "Frontend"
        if any(k in sl for k in ["data", "analytics", "ml", "model"]):
            return "Data Science"
        if any(k in sl for k in ["cloud", "aws", "azure", "gcp"]):
            return "Cloud"
        if any(k in sl for k in ["devops", "ci", "deploy", "container"]):
            return "DevOps"
        if any(k in sl for k in ["database", "db", "sql"]):
            return "Database"
        if any(k in sl for k in ["test", "qa", "quality"]):
            return "Testing"
        return "Other"

    def _validate_with_embeddings(
        self,
        skills: List[Dict[str, Any]],
        chunks: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        """
        Validate extracted skills against chunk content using embeddings.
        Penalizes skills with low semantic similarity to any chunk.
        """
        if not self.embedder or not skills:
            return skills

        try:
            chunk_texts = [c.get("text", "") for c in chunks if c.get("text", "").strip()]
            if not chunk_texts:
                return skills

            # Encode chunks
            chunk_embeddings = self.embedder.encode(chunk_texts)
            chunk_mean = np.mean(chunk_embeddings, axis=0)
            chunk_mean_norm = np.linalg.norm(chunk_mean)

            # Encode skill names
            skill_names = [s["skill"] for s in skills]
            skill_embeddings = self.embedder.encode(skill_names)

            for i, skill in enumerate(skills):
                skill_norm = np.linalg.norm(skill_embeddings[i])
                if skill_norm == 0 or chunk_mean_norm == 0:
                    continue

                similarity = float(
                    np.dot(chunk_mean, skill_embeddings[i]) /
                    (chunk_mean_norm * skill_norm)
                )

                # Apply semantic validation
                if similarity < 0.2:
                    # Very low relevance - penalize heavily
                    skill["confidence"] = max(0.3, skill["confidence"] - 0.2)
                    skill["semantic_similarity"] = round(similarity, 3)
                elif similarity > 0.5:
                    # Good relevance - small boost
                    skill["confidence"] = min(0.99, skill["confidence"] + 0.05)
                    skill["semantic_similarity"] = round(similarity, 3)

        except Exception as e:
            logger.warning(f"Embedding validation failed: {e}")

        return skills

    def format_for_graph_builder(
        self,
        skills: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        """
        Format extracted skills for the existing knowledge graph builder.
        Matches the exact schema expected by the visualization pipeline.
        """
        graph_skills = []
        for skill in skills:
            graph_skills.append({
                "name": skill["skill"],
                "domain": skill["domain"],
                "confidence": skill["confidence"],
                "detection_method": skill.get("detection_method", "rag_grounded"),
                "evidence": [skill.get("evidence", "")],
                "sectionEvidence": [{
                    "section": skill.get("section", "Unknown"),
                    "snippet": skill.get("evidence", "")[:240],
                    "score": skill["confidence"],
                }],
                "frequency": skill.get("frequency", 1),
            })
        return graph_skills


# ============================================================================
# High-Level Function: Extract Skills from PDF via RAG
# ============================================================================

def extract_skills_rag(
    pdf_path: str,
    rag_pipeline=None,
    embedder=None,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Full RAG skill extraction pipeline:
      1. Ingest PDF into RAG pipeline
      2. Retrieve all chunks
      3. Extract grounded skills from chunks
      4. Return (graph_ready_skills, raw_skill_details)

    Args:
        pdf_path: Path to PDF file
        rag_pipeline: Optional RAGPipeline instance
        embedder: Optional sentence-transformer for validation

    Returns:
        Tuple of (graph_format_skills, detailed_skills)
    """
    from rag_pipeline import get_rag_pipeline, extract_pdf_structured, chunk_document

    if rag_pipeline is None:
        rag_pipeline = get_rag_pipeline()

    # Ingest the PDF
    ingest_result = rag_pipeline.ingest_pdf(pdf_path)

    if ingest_result["status"] != "success":
        logger.warning(f"PDF ingest issue: {ingest_result}")
        return [], []

    filename = ingest_result["filename"]

    # Get all chunks for this document
    with rag_pipeline._driver.session() as session:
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

    # Extract skills from chunks
    extractor = RAGSkillExtractor(embedder=embedder)
    detailed_skills = extractor.extract_skills_from_chunks(chunks)
    graph_skills = extractor.format_for_graph_builder(detailed_skills)

    logger.info(
        f"RAG skill extraction complete: {len(graph_skills)} skills "
        f"from {len(chunks)} chunks ({filename})"
    )

    return graph_skills, detailed_skills


# ============================================================================
# Job Description Matching via RAG
# ============================================================================

def match_jd_against_resume(
    resume_filename: str,
    job_description: str,
    rag_pipeline=None,
) -> Dict[str, Any]:
    """
    Match a job description against a resume using RAG retrieval.
    Returns structured match analysis with evidence.
    """
    from rag_pipeline import get_rag_pipeline

    if rag_pipeline is None:
        rag_pipeline = get_rag_pipeline()

    # Retrieve resume chunks relevant to the JD
    chunks = rag_pipeline.retrieve(
        question=job_description,
        filename=resume_filename,
        top_k=10,
        use_graph_expansion=True,
    )

    if not chunks:
        return {
            "match_score": 0,
            "matched_skills": [],
            "missing_skills": [],
            "analysis": "No relevant resume content found for this job description.",
            "evidence": [],
        }

    # Extract skills from the resume's relevant chunks
    extractor = RAGSkillExtractor()
    resume_skills = extractor.extract_skills_from_chunks(chunks)

    # Extract required skills from JD
    jd_chunks = [{"text": job_description, "section": "Job Description", "chunk_id": "jd"}]
    jd_skills = extractor.extract_skills_from_chunks(jd_chunks, confidence_floor=0.3)

    # Match
    resume_skill_set = {s["skill"].lower() for s in resume_skills}
    jd_skill_set = {s["skill"].lower() for s in jd_skills}

    matched = [s for s in jd_skills if s["skill"].lower() in resume_skill_set]
    missing = [s for s in jd_skills if s["skill"].lower() not in resume_skill_set]

    match_score = round(len(matched) / max(len(jd_skills), 1) * 100, 1)

    # Build evidence from chunks
    evidence = [
        {
            "chunk_id": c["chunk_id"],
            "section": c.get("section", ""),
            "snippet": c["text"][:300],
            "similarity_score": c.get("similarity_score", 0.0),
        }
        for c in chunks[:6]
    ]

    return {
        "match_score": match_score,
        "matched_skills": [{"skill": s["skill"], "domain": s["domain"]} for s in matched],
        "missing_skills": [{"skill": s["skill"], "domain": s["domain"]} for s in missing],
        "resume_skills_found": len(resume_skills),
        "jd_skills_found": len(jd_skills),
        "evidence": evidence,
    }


# ============================================================================
# Singleton
# ============================================================================
_extractor_instance: Optional[RAGSkillExtractor] = None


def get_skill_extractor() -> RAGSkillExtractor:
    """Get or create the singleton RAGSkillExtractor."""
    global _extractor_instance
    if _extractor_instance is None:
        _extractor_instance = RAGSkillExtractor()
    return _extractor_instance
