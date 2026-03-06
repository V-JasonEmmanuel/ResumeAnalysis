"""
RAG Manager for 10-K Documents
Implements chunking, vector storage in Neo4j, and grounded question answering.
"""

import os
import json
import logging
from datetime import datetime
from typing import List, Dict, Any

try:
    from langchain_community.vectorstores import Neo4jVector
    from langchain_huggingface import HuggingFaceEmbeddings
    from langchain_text_splitters import RecursiveCharacterTextSplitter
    from langchain.chains import RetrievalQA
    from langchain.prompts import PromptTemplate
    from langchain_community.llms import HuggingFaceHub
    from langchain_huggingface import HuggingFacePipeline
except Exception:
    Neo4jVector = None
    HuggingFaceEmbeddings = None
    RecursiveCharacterTextSplitter = None
    RetrievalQA = None
    PromptTemplate = None
    HuggingFaceHub = None
    HuggingFacePipeline = None

try:
    from transformers import pipeline
except Exception:
    pipeline = None

logger = logging.getLogger(__name__)

class RAGManager:
    def __init__(self):
        # Configuration from environment
        self.uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
        self.user = os.getenv("NEO4J_USER", "neo4j")
        self.password = os.getenv("NEO4J_PASSWORD", "password")
        self.hf_token = os.getenv("HUGGINGFACE_TOKEN")
        
        # Initialize embeddings (HuggingFace local model)
        logger.info("Initializing HuggingFace embeddings...")
        if HuggingFaceEmbeddings is None:
            logger.warning("HuggingFaceEmbeddings unavailable; RAG features disabled")
            self.embeddings = None
        else:
            self.embeddings = HuggingFaceEmbeddings(model_name="all-MiniLM-L6-v2")
        
        # Initialize LLM
        if self.hf_token:
            logger.info("Initializing HuggingFaceHub LLM (Mistral-7B)...")
            try:
                self.llm = HuggingFaceHub(
                    repo_id="mistralai/Mistral-7B-Instruct-v0.2",
                    huggingfacehub_api_token=self.hf_token,
                    model_kwargs={"temperature": 0.1, "max_length": 512}
                )
            except Exception as e:
                logger.error(f"Failed to load Hub LLM: {e}. Falling back to local.")
                self._load_local_llm()
        else:
            self._load_local_llm()

    def _load_local_llm(self):
        logger.info("Initializing local LLM pipeline (google/flan-t5-small)...")
        try:
            if pipeline is None or HuggingFacePipeline is None:
                raise RuntimeError("transformers/langchain pipeline unavailable")
            hf_pipeline = pipeline(
                "text2text-generation", 
                model="google/flan-t5-small", 
                device=-1 # CPU
            )
            self.llm = HuggingFacePipeline(pipeline=hf_pipeline)
        except Exception as e:
            logger.error(f"Failed to load local LLM: {e}")
            self.llm = None

    def extract_entities(self, text: str) -> List[Dict[str, Any]]:
        """
        Extracts key entities from text to populate the visualization graph.
        Uses a simple keyword/entity extraction approach.
        """
        # For demonstration, we'll pick some important terms from the text
        # In a real app, we'd use a named entity recognition model
        import re
        words = re.findall(r'\b[A-Z][a-z]{3,}\b', text) # Simple capitalization heuristic
        common_words = ["Company", "Agreement", "Section", "Article", "Shares", "Board"]
        entities = list(set([w for w in words if w not in common_words]))[:20]
        
        return [{"id": f"entity_{i}", "label": e, "type": "skill", "domain": "Entity", "confidence": 0.9} for i, e in enumerate(entities)]

    def process_10k_json(self, json_data: Dict[str, Any], filename: str):
        """
        Processes a 10-K JSON document, chunks text, and stores in Neo4j vector index.
        Returns graph-compatible data.
        """
        logger.info(f"Processing 10-K JSON: {filename}")
        if Neo4jVector is None or self.embeddings is None or RecursiveCharacterTextSplitter is None:
            raise RuntimeError("RAG dependencies not available")
        
        # Step 1: Extract textual sections
        text_content = ""
        if isinstance(json_data, dict):
            for key, value in json_data.items():
                if isinstance(value, str):
                    text_content += f"\n\n### {key}\n{value}"
                elif isinstance(value, list):
                    text_content += f"\n\n### {key}\n" + " ".join([str(v) for v in value])
        else:
            text_content = str(json_data)

        # Step 2: Extract entities for visualization
        nodes = self.extract_entities(text_content)
        
        # Step 3: Chunk text
        text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=1000,
            chunk_overlap=200,
            add_start_index=True
        )
        chunks = text_splitter.split_text(text_content)
        logger.info(f"Created {len(chunks)} chunks from {filename}")

        # Step 4: Store in Neo4j Vector Index
        Neo4jVector.from_texts(
            texts=chunks,
            embedding=self.embeddings,
            url=self.uri,
            username=self.user,
            password=self.password,
            index_name=f"vector_index_{filename.replace('.', '_')}",
            node_label="Chunk",
            text_node_property="text",
            embedding_node_property="embedding",
            metadata=[{"source": filename} for _ in chunks]
        )
        
        # Step 5: Construct graph structure for visualization
        edges = []
        for i in range(len(nodes) - 1):
            edges.append({"source": nodes[i]['id'], "target": nodes[i+1]['id'], "type": "sequence", "weight": 0.5})
            
        metrics = {
            "depthScore": 8.0,
            "breadthScore": 5,
            "classification": "10-K RAG Analysis",
            "domainStats": [{"domain": "Entity", "confidence": 0.9}]
        }

        return {
            "nodes": nodes,
            "edges": edges,
            "domains": [{"name": "Entity", "skillCount": len(nodes), "avgConfidence": 0.9}],
            "metrics": metrics,
            "metadata": {
                "filename": filename,
                "processedAt": datetime.now().isoformat(),
                "chunkCount": len(chunks),
                "is_10k": True
            }
        }

    def ask_question(self, question: str, filename: str) -> str:
        """
        Retrieves relevant chunks and generates a grounded answer.
        """
        if not self.llm:
            return "LLM not initialized properly."

        if Neo4jVector is None or RetrievalQA is None or PromptTemplate is None:
            return "RAG dependencies not available."

        # Setup vector store for retrieval
        vector_db = Neo4jVector.from_existing_index(
            embedding=self.embeddings,
            url=self.uri,
            username=self.user,
            password=self.password,
            index_name=f"vector_index_{filename.replace('.', '_')}",
        )

        # Custom prompt for groundedness
        template = """
        Use the following pieces of context to answer the question at the end. 
        If you don't know the answer, just say that you don't know, don't try to make up an answer.
        Grounded strictly in the retrieved content only.

        {context}

        Question: {question}
        Helpful Answer:"""
        
        QA_CHAIN_PROMPT = PromptTemplate(
            input_variables=["context", "question"],
            template=template,
        )

        # Create QA chain
        qa_chain = RetrievalQA.from_chain_type(
            llm=self.llm,
            chain_type="stuff",
            retriever=vector_db.as_retriever(search_kwargs={'k': 3}),
            chain_type_kwargs={"prompt": QA_CHAIN_PROMPT}
        )

        result = qa_chain({"query": question})
        return result["result"]

    def analyze_profile(self, text: str, is_team: bool = False) -> Dict[str, Any]:
        """Generate detailed role analysis, improvements, and summary."""
        if not self.llm:
            return {
                "role": "General Specialist" if not is_team else "Cross-functional Team",
                "improvements": ["Acquire more niche certifications", "Focus on cloud-native patterns"],
                "summary": "Profile shows strong foundations in technical areas."
            }

        prompt = f"""
        Analyze the following {'team' if is_team else 'individual'} resume/profile data.
        Provide:
        1. Role Suitability: What specific role(s) is this {'team' if is_team else 'person'} best suited for?
        2. Improvement Areas: What key skills or certifications are missing?
        3. Executive Summary: A 2-sentence professional summary.
        4. {'Team Classification (e.g. AI Team, Backend Team, etc.)' if is_team else 'Career Path advice'}.

        Data: {text[:4000]}

        Return ONLY a JSON object with keys: "role", "improvements", "summary", "classification".
        """
        
        try:
            if hasattr(self.llm, "invoke"):
                response = self.llm.invoke(prompt)
            else:
                response = self.llm(prompt)
            
            # Simple JSON extraction or fallback
            import json
            # Attempt to find JSON in response text if LLM returns text
            import re
            match = re.search(r'\{.*\}', str(response), re.DOTALL)
            if match:
                return json.loads(match.group())
            return {
                "role": "Consultant",
                "improvements": ["Deepen domain specific knowledge"],
                "summary": "Strong technical background with good versatility.",
                "classification": "Technical Cluster" if is_team else "Generalist"
            }
        except Exception as e:
            logger.error(f"Analysis failed: {e}")
            return {"role": "Error", "improvements": [], "summary": "Analysis unavailable", "classification": "Unknown"}

    def generate_interview_questions(self, text: str, role: str = "Software Engineer") -> List[str]:
        """Generate tailored interview questions based on the resume."""
        if not self.llm:
            return ["Tell me about your most challenging project.", "How do you handle technical debt?"]

        prompt = f"""
        Acting as a senior interviewer for the role of {role}, generate 5 challenging technical 
        and behavioral questions for a candidate with the following profile:
        
        Profile: {text[:2000]}
        
        Return exactly 5 questions as a bulleted list.
        """
        
        try:
            if hasattr(self.llm, "invoke"):
                response = self.llm.invoke(prompt)
            else:
                response = self.llm(prompt)
            
            res_str = str(response)
            questions = [q.strip() for q in res_str.split('\n') if '?' in q][:5]
            if not questions:
                return ["Tell me about your technical stack.", "How do you work in a team?"]
            return questions
        except Exception as e:
            logger.error(f"Question generation failed: {e}")
            return ["Error generating questions"]

# Singleton
_rag_instance = None

def get_rag_manager():
    global _rag_instance
    if _rag_instance is None:
        _rag_instance = RAGManager()
    return _rag_instance
