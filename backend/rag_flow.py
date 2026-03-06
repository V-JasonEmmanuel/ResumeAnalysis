"""
RAG Flow: PDF → Chunks → Neo4j → Vectors → RAG Chatbot
One simple flow as requested:
1. Load PDF → understand structure
2. Break long text into chunks
3. Store each chunk as a node in Neo4j
4. Convert chunks into vectors
5. Build vector index for similarity search
6. User asks question
7. Relevant chunks retrieved
8. LLM answers using only those chunks
9. Hallucinations blocked
"""

import os
import json
import uuid
import logging
from typing import List, Dict, Any, Optional
from PyPDF2 import PdfReader
from langchain_neo4j import Neo4jVector
from langchain_openai import OpenAIEmbeddings, ChatOpenAI
from neo4j import GraphDatabase

logger = logging.getLogger(__name__)

class SimpleTextSplitter:
    """Simple text splitter without heavy dependencies"""
    def __init__(self, chunk_size=1000, chunk_overlap=200):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
    
    def split_text(self, text):
        """Split text into chunks with overlap"""
        if not text:
            return []
        
        chunks = []
        start = 0
        text_len = len(text)
        
        while start < text_len:
            end = start + self.chunk_size
            if end > text_len:
                end = text_len
            
            chunk = text[start:end]
            chunks.append(chunk)
            
            if end == text_len:
                break
            
            start = end - self.chunk_overlap
        
        return chunks

class RAGFlow:
    def __init__(self):
        """Initialize RAG Flow with OpenAI and Neo4j connections."""
        self.openai_api_key = os.getenv("OPENAI_API_KEY")
        if not self.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY not set in environment")
        
        self.neo4j_uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
        self.neo4j_user = os.getenv("NEO4J_USER", "neo4j")
        self.neo4j_password = os.getenv("NEO4J_PASSWORD", "password")
        
        # Initialize OpenAI embeddings
        self.embeddings = OpenAIEmbeddings(
            openai_api_key=self.openai_api_key,
            model="text-embedding-3-small"
        )
        
        # Initialize Neo4j driver
        self.driver = GraphDatabase.driver(
            self.neo4j_uri,
            auth=(self.neo4j_user, self.neo4j_password)
        )
        
        # Initialize vector store
        self.vector_store = Neo4jVector(
            embedding=self.embeddings,
            url=self.neo4j_uri,
            username=self.neo4j_user,
            password=self.neo4j_password,
            index_name="docChunks",
            node_label="DocChunk",
            text_node_property="text",
            embedding_node_property="embedding",
            search_type="hybrid"  # Uses both vector and keyword search
        )
        
        # Initialize LLM
        self.llm = ChatOpenAI(
            openai_api_key=self.openai_api_key,
            model="gpt-3.5-turbo",
            temperature=0
        )
        
        # Initialize text splitter
        self.text_splitter = SimpleTextSplitter(
            chunk_size=1000,
            chunk_overlap=200
        )
        
        logger.info("RAG Flow initialized successfully")

    def extract_text_from_pdf(self, pdf_path: str) -> Dict[str, Any]:
        """Extract text and structure from PDF."""
        try:
            reader = PdfReader(pdf_path)
            full_text = ""
            sections = []
            
            for i, page in enumerate(reader.pages):
                page_text = page.extract_text()
                if page_text.strip():
                    full_text += page_text + "\n"
                    # Simple section detection (you can enhance this)
                    if any(marker in page_text.upper() for marker in ["EXPERIENCE", "EDUCATION", "SKILLS", "PROJECTS"]):
                        sections.append({
                            "page": i + 1,
                            "text": page_text.strip(),
                            "type": "section"
                        })
            
            # If no sections detected, treat entire text as one section
            if not sections:
                sections = [{
                    "page": 1,
                    "text": full_text.strip(),
                    "type": "full_document"
                }]
            
            return {
                "filename": os.path.basename(pdf_path),
                "full_text": full_text.strip(),
                "sections": sections,
                "total_pages": len(reader.pages)
            }
        except Exception as e:
            logger.error(f"PDF extraction failed: {e}")
            raise

    def create_chunks(self, document: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Break document text into chunks with metadata."""
        chunks = []
        
        for section in document["sections"]:
            section_chunks = self.text_splitter.split_text(section["text"])
            
            for i, chunk_text in enumerate(section_chunks):
                chunk_id = f"{document['filename']}::{section['type']}::{i}::{uuid.uuid4().hex}"
                
                chunk = {
                    "chunk_id": chunk_id,
                    "text": chunk_text,
                    "metadata": {
                        "filename": document["filename"],
                        "section_type": section["type"],
                        "page": section["page"],
                        "chunk_index": i,
                        "total_pages": document["total_pages"]
                    }
                }
                chunks.append(chunk)
        
        logger.info(f"Created {len(chunks)} chunks from {document['filename']}")
        return chunks

    def store_chunks_in_neo4j(self, chunks: List[Dict[str, Any]]) -> str:
        """Store chunks as nodes in Neo4j and create vector index."""
        document_id = chunks[0]["metadata"]["filename"] if chunks else "unknown"
        
        # Create document node
        with self.driver.session() as session:
            session.run(
                """
                MERGE (d:Document {filename: $filename})
                SET d.uploaded_at = datetime()
                """,
                filename=document_id
            )
        
        # Store chunks in vector store (this creates Neo4j nodes automatically)
        texts = [chunk["text"] for chunk in chunks]
        metadatas = [
            {
                **chunk["metadata"],
                "chunk_id": chunk["chunk_id"]
            }
            for chunk in chunks
        ]
        ids = [chunk["chunk_id"] for chunk in chunks]
        
        self.vector_store.add_texts(
            texts=texts,
            metadatas=metadatas,
            ids=ids
        )
        
        # Link chunks to document
        with self.driver.session() as session:
            for chunk in chunks:
                session.run(
                    """
                    MATCH (d:Document {filename: $filename})
                    MATCH (c:DocChunk {chunk_id: $chunk_id})
                    MERGE (d)-[:HAS_CHUNK]->(c)
                    """,
                    filename=document_id,
                    chunk_id=chunk["chunk_id"]
                )
        
        logger.info(f"Stored {len(chunks)} chunks in Neo4j for {document_id}")
        return document_id

    def process_pdf(self, pdf_path: str) -> str:
        """Complete flow: PDF → chunks → Neo4j → vectors."""
        # Step 1: Load PDF and understand structure
        document = self.extract_text_from_pdf(pdf_path)
        
        # Step 2: Break into chunks
        chunks = self.create_chunks(document)
        
        # Step 3 & 4 & 5: Store chunks, generate vectors, build index
        document_id = self.store_chunks_in_neo4j(chunks)
        
        return document_id

    def ask_question(self, question: str, filename: Optional[str] = None) -> Dict[str, Any]:
        """Step 6-9: Retrieve relevant chunks and generate grounded answer."""
        try:
            source_docs = self.vector_store.similarity_search(question, k=5)
            if filename:
                source_docs = [doc for doc in source_docs if doc.metadata.get("filename") == filename]
            if not source_docs:
                return {
                    "answer": "I don't have enough information to answer this question.",
                    "source_chunks": []
                }
            context = "\n\n---\n\n".join([doc.page_content for doc in source_docs])
            prompt = (
                "You are a helpful assistant. Use ONLY the following context to answer the question. "
                "If the context doesn't contain the answer, say \"I don't have enough information to answer this question.\" "
                "Do not use any external knowledge or make up information.\n\n"
                f"Context:\n{context}\n\nQuestion: {question}\n\nAnswer:"
            )
            response = self.llm.invoke(prompt)
            answer = response.content if hasattr(response, "content") else str(response)
            return {
                "answer": answer,
                "source_chunks": [
                    {
                        "text": doc.page_content,
                        "metadata": doc.metadata
                    }
                    for doc in source_docs
                ]
            }
        except Exception as e:
            logger.error(f"Question answering failed: {e}")
            return {
                "answer": "Sorry, I encountered an error processing your question.",
                "source_chunks": []
            }

    def list_documents(self) -> List[Dict[str, Any]]:
        """List all processed documents."""
        with self.driver.session() as session:
            result = session.run(
                """
                MATCH (d:Document)
                OPTIONAL MATCH (d)-[:HAS_CHUNK]->(c:DocChunk)
                RETURN d.filename as filename, 
                       d.uploaded_at as uploaded_at,
                       count(c) as chunk_count
                ORDER BY d.uploaded_at DESC
                """
            )
            return [
                {
                    "filename": record["filename"],
                    "uploaded_at": str(record["uploaded_at"]),
                    "chunk_count": record["chunk_count"]
                }
                for record in result
            ]

    def delete_document(self, filename: str) -> bool:
        """Delete a document and all its chunks."""
        try:
            with self.driver.session() as session:
                result = session.run(
                    """
                    MATCH (d:Document {filename: $filename})-[:HAS_CHUNK]->(c:DocChunk)
                    DETACH DELETE d, c
                    RETURN count(d) as deleted
                    """,
                    filename=filename
                )
                deleted_count = result.single()["deleted"]
                logger.info(f"Deleted document {filename} and {deleted_count} associated nodes")
                return True
        except Exception as e:
            logger.error(f"Failed to delete document {filename}: {e}")
            return False

    def close(self):
        """Close Neo4j connection."""
        if self.driver:
            self.driver.close()
            logger.info("Neo4j connection closed")

# Singleton instance
_rag_flow_instance: Optional[RAGFlow] = None

def get_rag_flow() -> RAGFlow:
    """Get or create the singleton RAG Flow instance."""
    global _rag_flow_instance
    if _rag_flow_instance is None:
        _rag_flow_instance = RAGFlow()
    return _rag_flow_instance

def close_rag_flow():
    """Close the singleton RAG Flow instance."""
    global _rag_flow_instance
    if _rag_flow_instance:
        _rag_flow_instance.close()
        _rag_flow_instance = None
