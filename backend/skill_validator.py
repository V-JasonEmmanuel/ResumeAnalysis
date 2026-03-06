"""
HuggingFace Skill Validator
Extracts and validates skills from resume text using HuggingFace embeddings
"""

import os
import re
import logging
from typing import List, Dict, Any, Tuple
import numpy as np

try:
    from sentence_transformers import SentenceTransformer
except Exception:
    SentenceTransformer = None

try:
    from transformers import pipeline
except Exception:
    pipeline = None

logger = logging.getLogger(__name__)


class SkillValidator:
    """
    Validates and extracts skills from resume text using HuggingFace models.
    
    Design rationale:
    - Uses sentence-transformers for semantic similarity
    - Employs NER (Named Entity Recognition) for skill extraction
    - Calculates confidence scores based on context
    - Provides evidence extraction for explainability
    """
    
    SECTION_FOCUS = ["project", "projects", "about", "summary", "profile", "overview"]

    def __init__(self, hf_token: str = None):
        """
        Initialize HuggingFace models.
        
        Args:
            hf_token: HuggingFace API token (optional for public models)
        """
        self.hf_token = hf_token
        
        # Load sentence transformer for embeddings
        logger.info("Loading sentence transformer model...")
        if SentenceTransformer is None:
            logger.warning("SentenceTransformer unavailable; running in fallback mode")
            self.embedder = None
        else:
            self.embedder = SentenceTransformer('all-MiniLM-L6-v2')
        
        # Load Zero-Shot Classification for AI validation
        logger.info("Loading Zero-Shot Classification model...")
        if pipeline is None:
            logger.warning("transformers pipeline unavailable; AI validation disabled")
            self.classifier = None
        else:
            try:
                self.classifier = pipeline(
                    "zero-shot-classification",
                    model="typeform/distilbert-base-uncased-mnli"
                )
            except Exception as e:
                logger.warning(f"Failed to initialize classifier: {str(e)}")
                self.classifier = None
        
        # Common skill keywords for validation
        self.skill_domains = {
            'Programming': ['python', 'java', 'javascript', 'c++', 'ruby', 'go', 'rust', 'typescript', 'php', 'swift', 'scripting', 'bash', 'shell'],
            'Data Science': ['machine learning', 'deep learning', 'data analysis', 'statistics', 'pandas', 'numpy', 'scikit-learn', 'pytorch', 'tensorflow', 'keras'],
            'Google-Native': ['vertex ai', 'gemini', 'google cloud', 'gcp', 'bigquery', 'looker', 'dialogflow', 'palm 2', 'google kubernetes engine'],
            'AWS-Native': ['amazon sagemaker', 'aws lambda', 'amazon s3', 'amazon dynamodb', 'amazon bedrock', 'aws step functions', 'amazon cloudwatch', 'aws x-ray', 'amazon opensearch'],
            'Azure-Native': ['azure cognitive services', 'azure machine learning', 'azure devops', 'azure functions', 'azure cosmos db', 'microsoft entra id', 'azure monitor', 'microsoft blob storage', 'azure ai foundry'],
            'Open-Source': ['langgraph', 'langchain', 'ollama', 'mistral ai', 'faiss', 'milvus', 'qdrant', 'llamaindex', 'ray serve', 'fastapi', 'opentelemetry', 'langsmith'],
            'Cloud': ['docker', 'kubernetes', 'terraform', 'cloud computing', 'firebase', 'heroku', 'digitalocean'],
            'Database': ['sql', 'mongodb', 'postgresql', 'mysql', 'redis', 'cassandra', 'neo4j', 'oracle', 'sqlite', 'elasticsearch'],
            'Frontend': ['react', 'vue', 'angular', 'html', 'css', 'sass', 'webpack', 'next.js', 'typescript', 'jquery', 'bootstrap', 'tailwind'],
            'Backend': ['node.js', 'django', 'flask', 'spring', 'express', 'fastapi', 'rails', 'laravel', 'asp.net', 'golang', 'microservices'],
            'DevOps': ['ci/cd', 'jenkins', 'gitlab', 'github actions', 'ansible', 'puppet', 'git', 'github', 'bitbucket', 'docker', 'kubernetes'],
            'Management': ['agile', 'scrum', 'project management', 'leadership', 'team management', 'jira', 'confluence', 'trello'],
            'Communication': ['presentation', 'technical writing', 'documentation', 'stakeholder management', 'english', 'soft skills']
        }
        
        logger.info("SkillValidator initialized successfully")
    
    def extract_skills(self, resume_text: str) -> List[Dict[str, Any]]:
        """
        Extract skills from resume text with confidence scores.
        
        Args:
            resume_text: Full text of the resume
            
        Returns:
            List of skill dictionaries with name, domain, confidence, evidence
        """
        skills = []
        
        # Method 1: Keyword matching with context
        keyword_skills = self._extract_by_keywords(resume_text)
        skills.extend(keyword_skills)
        
        # Method 2: AI-aided entity extraction (candidate finding)
        candidate_skills = self._extract_candidates(resume_text)
        
        # Method 3: AI Validation
        validated_skills = self._validate_candidates_with_ai(candidate_skills)
        skills.extend(validated_skills)
        
        # Deduplicate and merge
        skills = self._deduplicate_skills(skills)
        
        # Calculate semantic similarity for validation
        skills = self._validate_with_embeddings(skills, resume_text)

        # Section-aware RAG validation (Projects/About focus)
        sections = self._extract_sections(resume_text)
        section_index = self._build_section_index(sections)
        skills = self._validate_with_sections(skills, section_index)
        
        logger.info(f"Extracted {len(skills)} skills from resume")
        return skills
    
    def _extract_by_keywords(self, text: str) -> List[Dict[str, Any]]:
        """Extract skills using keyword matching."""
        skills = []
        text_lower = text.lower()
        
        for domain, keywords in self.skill_domains.items():
            for keyword in keywords:
                # Find all occurrences with context
                pattern = rf'\b{re.escape(keyword)}\b'
                matches = list(re.finditer(pattern, text_lower, re.IGNORECASE))
                
                if matches:
                    # Extract evidence (surrounding context)
                    evidence = []
                    for match in matches[:3]:  # Max 3 evidence pieces
                        start = max(0, match.start() - 50)
                        end = min(len(text), match.end() + 50)
                        context = text[start:end].strip()
                        evidence.append(context)
                    
                    # Calculate confidence based on frequency and context
                    confidence = min(0.5 + (len(matches) * 0.1), 0.95)
                    
                    skills.append({
                        'name': keyword.title(),
                        'domain': domain,
                        'confidence': confidence,
                        'detection_method': 'keyword_matching',
                        'evidence': evidence,
                        'frequency': len(matches)
                    })
        
        return skills
    
    def _classify_domain(self, skill_name: str) -> str:
        """Classify a skill into a domain using keyword matching and context."""
        skill_lower = skill_name.lower()
        
        # Priority 1: Check if it's an educational institution or common non-skill ORG
        org_patterns = [
            r'university', r'college', r'institute', r'school', r'academy',
            r'inc\.', r'llc', r'corp', r'limited', r'technologies', r'solutions'
        ]
        if any(re.search(f'\\b{p}\\b', skill_lower) for p in org_patterns):
            return 'ORGANIZATION'

        # Priority 2: Try RAG skill extractor's comprehensive canonical map
        try:
            from rag_skill_extractor import SKILL_CANONICAL
            if skill_lower in SKILL_CANONICAL:
                return SKILL_CANONICAL[skill_lower][1]
        except Exception:
            pass

        # Priority 3: Direct match in skill domains
        for domain, keywords in self.skill_domains.items():
            if skill_lower in [k.lower() for k in keywords]:
                return domain
            # Also check if skill contains any keyword
            for k in keywords:
                if re.search(rf'\b{re.escape(k.lower())}\b', skill_lower):
                    return domain
        
        return 'Other'

    def _extract_candidates(self, text: str) -> List[str]:
        """Extract candidate phrases that might be skills using refined patterns."""
        candidates = set()
        
        # Pattern 1: Capitalized technical terms with common suffixes/components
        # e.g. React.js, Node.js, C#, .NET, TensorFlow, GCP
        tech_patterns = [
            r'\b[A-Z][a-zA-Z0-9+#\.]*\b',
            r'\b[a-z]{1,2}[A-Z][a-zA-Z]+\b', # camelCase
            r'\b(?:AWS|GCP|Azure|REST|API|SQL|NoSQL)\b', # Acronyms
            r'\b[A-Za-z]+[0-9]+[A-Za-z]*\b' # alphanumeric like Python3
        ]
        
        for pattern in tech_patterns:
            matches = re.finditer(pattern, text)
            for m in matches:
                phrase = m.group().strip()
                # Filter out very short or long noisy strings
                if 1 < len(phrase) < 25 and not phrase.lower() in ['the', 'and', 'for', 'with', 'from']:
                    candidates.add(phrase)
        
        # Pattern 2: Typical list formats in Skill sections
        # Look for comma-separated or pipe-separated lists of short phrases
        list_patterns = [
            r'(?<=:)\s*([A-Za-z0-9+#\. ]+)(?:,\s*[A-Za-z0-9+#\. ]+)+',
            r'(?<=\|)\s*([A-Za-z0-9+#\. ]+)(?=\s*\|)'
        ]
        for pattern in list_patterns:
            matches = re.finditer(pattern, text)
            for m in matches:
                items = m.group().split(',')
                for item in items:
                    clean_item = item.strip()
                    if 2 < len(clean_item) < 30:
                        candidates.add(clean_item)
        
        return list(candidates)

    def _validate_candidates_with_ai(self, candidates: List[str]) -> List[Dict[str, Any]]:
        """Validate candidate phrases using Zero-Shot Classification."""
        if self.classifier is None:
            return []
        if not candidates:
            return []
            
        validated = []
        # Limit to top 20 candidates for performance
        candidates = candidates[:20]
        
        labels = ["Professional Skill", "Software Tool", "Place or Entity", "Person Name"]
        
        try:
            results = self.classifier(candidates, candidate_labels=labels)
            
            # If results is a single dict (when candidates is a single string), wrap in list
            if isinstance(results, dict):
                results = [results]
                
            for res in results:
                # Check if "Professional Skill" or "Software Tool" is the top label
                top_label = res['labels'][0]
                top_score = res['scores'][0]
                
                if top_label in ["Professional Skill", "Software Tool"] and top_score > 0.6:
                    skill_name = res['sequence']
                    domain = self._classify_domain(skill_name)
                    
                    if domain != 'ORGANIZATION':
                        validated.append({
                            'name': skill_name,
                            'domain': domain,
                            'confidence': float(top_score),
                            'detection_method': 'ai_validation',
                            'evidence': [f"Identified as {top_label} via AI validation"],
                            'frequency': 1
                        })
        except Exception as e:
            logger.warning(f"AI validation failed: {str(e)}")
            
        return validated
    
    def _deduplicate_skills(self, skills: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Remove duplicate skills and merge evidence."""
        unique_skills = {}
        
        for skill in skills:
            name_lower = skill['name'].lower()
            
            if name_lower in unique_skills:
                # Merge evidence and update confidence
                existing = unique_skills[name_lower]
                existing['evidence'].extend(skill['evidence'])
                existing['confidence'] = max(existing['confidence'], skill['confidence'])
                existing['frequency'] += skill.get('frequency', 1)
            else:
                unique_skills[name_lower] = skill
        
        return list(unique_skills.values())
    
    def _validate_with_embeddings(self, skills: List[Dict[str, Any]], resume_text: str) -> List[Dict[str, Any]]:
        """
        Validate skills using semantic similarity with resume context.
        Uses more robust comparison by sampling multiple parts of the resume.
        """
        if not skills:
            return skills
        if self.embedder is None:
            return skills
        
        try:
            # Sample different parts of the resume for broader context
            text_samples = [
                resume_text[:1000],  # Beginning (Summary)
                resume_text[len(resume_text)//2 : len(resume_text)//2 + 1000], # Middle (Experience)
                resume_text[-1000:]  # End (Skills/Education)
            ]
            sample_embeddings = self.embedder.encode(text_samples)
            # Average embedding for the whole context
            context_embedding = np.mean(sample_embeddings, axis=0)
            
            skill_names = [s['name'] for s in skills]
            skill_embeddings = self.embedder.encode(skill_names)
            
            for i, skill in enumerate(skills):
                similarity = np.dot(context_embedding, skill_embeddings[i]) / (
                    np.linalg.norm(context_embedding) * np.linalg.norm(skill_embeddings[i])
                )
                
                # Boost confidence based on semantic similarity
                # Base detection gives some confidence, similarity adds validity
                if similarity > 0.4:
                    semantic_boost = (similarity - 0.4) * 0.5 # Up to 30% boost
                    skill['confidence'] = min(skill['confidence'] + semantic_boost, 1.0)
                
                skill['semantic_similarity'] = float(similarity)
        
        except Exception as e:
            logger.warning(f"Embedding validation failed: {str(e)}")
        
        return skills

    def _extract_sections(self, text: str) -> List[Dict[str, str]]:
        """Lightweight resume section parser for RAG evidence."""
        sections: List[Dict[str, str]] = []
        current_name = "Full"
        buffer: List[str] = []

        def flush():
            nonlocal buffer, current_name
            block = "\n".join(buffer).strip()
            if block:
                sections.append({"name": current_name, "text": block})
            buffer = []

        for raw_line in (text or "").splitlines():
            line = raw_line.strip()
            if not line:
                buffer.append("")
                continue
            normalized = line.lower()
            looks_like_heading = False
            if len(line) <= 60:
                if line.endswith(":"):
                    looks_like_heading = True
                elif line.isupper() and len(line.split()) <= 6:
                    looks_like_heading = True
                elif any(h in normalized for h in self.SECTION_FOCUS):
                    looks_like_heading = True
            if looks_like_heading:
                flush()
                current_name = line.rstrip(":").strip().title()
                continue
            buffer.append(line)

        flush()
        return sections or [{"name": "Full", "text": text or ""}]

    def _build_section_index(self, sections: List[Dict[str, str]]) -> List[Dict[str, Any]]:
        """Create mini RAG index using Projects/About sections."""
        if not sections or self.embedder is None:
            return []

        focus_blocks = []
        for section in sections:
            name = section.get("name", "Unknown")
            normalized = name.lower()
            if not any(key in normalized for key in self.SECTION_FOCUS):
                continue
            sentences = re.split(r'(?<=[.!?])\s+', section.get("text", ""))
            for sent in sentences:
                snippet = (sent or "").strip()
                if len(snippet) < 15:
                    continue
                focus_blocks.append({
                    "section": name,
                    "text": snippet
                })

        if not focus_blocks:
            return []

        embeddings = self.embedder.encode([blk["text"] for blk in focus_blocks])
        for blk, emb in zip(focus_blocks, embeddings):
            blk["embedding"] = emb
        return focus_blocks

    def _validate_with_sections(self, skills: List[Dict[str, Any]], section_index: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Boost confidence using section-aware semantic search (Projects/About)."""
        if not skills or not section_index or self.embedder is None:
            return skills

        section_embeddings = np.array([blk["embedding"] for blk in section_index])
        section_norms = np.linalg.norm(section_embeddings, axis=1)

        for skill in skills:
            try:
                vector = self.embedder.encode([skill['name']])[0]
            except Exception:
                continue
            vector_norm = np.linalg.norm(vector)
            if vector_norm == 0:
                continue
            sims = np.dot(section_embeddings, vector) / (section_norms * vector_norm + 1e-12)
            best_idx = int(np.argmax(sims))
            best_score = float(sims[best_idx])
            if best_score < 0.35:
                continue
            evidence_entry = {
                "section": section_index[best_idx]['section'],
                "snippet": section_index[best_idx]['text'][:240],
                "score": round(best_score, 3)
            }
            skill.setdefault('sectionEvidence', []).append(evidence_entry)
            skill.setdefault('confidence_breakdown', {}).update({
                'base': round(skill['confidence'], 3),
                'sectionBoost': round(best_score * 0.25, 3)
            })
            skill['confidence'] = float(min(1.0, skill['confidence'] + best_score * 0.25))

        return skills
    
    def calculate_skill_similarity(self, skill1: str, skill2: str) -> float:
        """
        Calculate semantic similarity between two skills.
        
        Args:
            skill1: First skill name
            skill2: Second skill name
            
        Returns:
            Similarity score (0-1)
        """
        try:
            if self.embedder is None:
                return 1.0 if skill1.strip().lower() == skill2.strip().lower() else 0.0
            embeddings = self.embedder.encode([skill1, skill2])
            similarity = np.dot(embeddings[0], embeddings[1]) / (
                np.linalg.norm(embeddings[0]) * np.linalg.norm(embeddings[1])
            )
            return float(similarity)
        except Exception as e:
            logger.error(f"Similarity calculation failed: {str(e)}")
            return 0.0


# Singleton instance
_validator_instance = None


def get_validator() -> SkillValidator:
    """Get or create the singleton SkillValidator instance."""
    global _validator_instance
    
    if _validator_instance is None:
        hf_token = os.getenv("HUGGINGFACE_TOKEN")
        _validator_instance = SkillValidator(hf_token)
    
    return _validator_instance
