"""
Simple RAG Flow - Minimal dependencies
PDF → Chunks → Neo4j → OpenAI RAG
"""

import os
import json
import uuid
import logging
import re
from typing import List, Dict, Any, Optional
from PyPDF2 import PdfReader
import openai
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

class SimpleRAG:
    def __init__(self):
        """Initialize Simple RAG with OpenAI and Neo4j."""
        self.openai_api_key = os.getenv("OPENAI_API_KEY")
        if not self.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY not set in environment")
        
        openai.api_key = self.openai_api_key
        
        self.neo4j_uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
        self.neo4j_user = os.getenv("NEO4J_USER", "neo4j")
        self.neo4j_password = os.getenv("NEO4J_PASSWORD", "password")
        
        # Initialize Neo4j driver
        self.driver = GraphDatabase.driver(
            self.neo4j_uri,
            auth=(self.neo4j_user, self.neo4j_password)
        )
        
        # Initialize text splitter
        self.text_splitter = SimpleTextSplitter(
            chunk_size=1000,
            chunk_overlap=200
        )
        
        logger.info("Simple RAG initialized successfully")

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
                    # Simple section detection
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
        """Store chunks as nodes in Neo4j."""
        document_id = chunks[0]["metadata"]["filename"] if chunks else "unknown"
        
        with self.driver.session() as session:
            # Create document node
            session.run(
                """
                MERGE (d:Document {filename: $filename})
                SET d.uploaded_at = datetime()
                """,
                filename=document_id
            )
            
            # Create chunk nodes
            for chunk in chunks:
                session.run(
                    """
                    CREATE (c:Chunk {
                        chunk_id: $chunk_id,
                        text: $text,
                        filename: $filename,
                        section_type: $section_type,
                        page: $page,
                        chunk_index: $chunk_index
                    })
                    """,
                    chunk_id=chunk["chunk_id"],
                    text=chunk["text"],
                    filename=chunk["metadata"]["filename"],
                    section_type=chunk["metadata"]["section_type"],
                    page=chunk["metadata"]["page"],
                    chunk_index=chunk["metadata"]["chunk_index"]
                )
                
                # Link to document
                session.run(
                    """
                    MATCH (d:Document {filename: $filename})
                    MATCH (c:Chunk {chunk_id: $chunk_id})
                    MERGE (d)-[:HAS_CHUNK]->(c)
                    """,
                    filename=document_id,
                    chunk_id=chunk["chunk_id"]
                )
        
        logger.info(f"Stored {len(chunks)} chunks in Neo4j for {document_id}")
        return document_id

    def process_pdf(self, pdf_path: str) -> str:
        """Complete flow: PDF → chunks → Neo4j."""
        # Step 1: Load PDF and understand structure
        document = self.extract_text_from_pdf(pdf_path)
        
        # Step 2: Break into chunks
        chunks = self.create_chunks(document)
        
        # Step 3: Store chunks in Neo4j
        document_id = self.store_chunks_in_neo4j(chunks)
        
        return document_id

    def search_chunks(self, question: str, filename: str = None, limit: int = 5) -> List[Dict[str, Any]]:
        """Search for relevant chunks using keyword matching."""
        with self.driver.session() as session:
            if filename:
                # Search within specific document
                result = session.run(
                    """
                    MATCH (d:Document {filename: $filename})-[:HAS_CHUNK]->(c:Chunk)
                    WHERE toLower(c.text) CONTAINS toLower($question)
                    RETURN c.chunk_id as chunk_id, c.text as text, c.filename as filename,
                           c.section_type as section_type, c.page as page
                    LIMIT $limit
                    """,
                    filename=filename,
                    question=question,
                    limit=limit
                )
            else:
                # Search all documents
                result = session.run(
                    """
                    MATCH (c:Chunk)
                    WHERE toLower(c.text) CONTAINS toLower($question)
                    RETURN c.chunk_id as chunk_id, c.text as text, c.filename as filename,
                           c.section_type as section_type, c.page as page
                    LIMIT $limit
                    """,
                    question=question,
                    limit=limit
                )
            
            chunks = []
            for record in result:
                chunks.append({
                    "chunk_id": record["chunk_id"],
                    "text": record["text"],
                    "filename": record["filename"],
                    "section_type": record["section_type"],
                    "page": record["page"]
                })
            
            return chunks

    def ask_question(self, question: str, filename: str = None) -> Dict[str, Any]:
        """Answer question using retrieved chunks."""
        try:
            # Retrieve relevant chunks
            chunks = self.search_chunks(question, filename, limit=5)
            
            if not chunks:
                return {
                    "answer": "I don't have enough information to answer this question.",
                    "source_chunks": []
                }
            
            # Build context from chunks
            context = "\n\n---\n\n".join([f"From {c['filename']} (Page {c['page']}):\n{c['text']}" for c in chunks])
            
            # Create strict prompt
            system_prompt = """You are a helpful assistant. Use ONLY the following context to answer the question. 
            If the context doesn't contain the answer, say "I don't have enough information to answer this question."
            Do not use any external knowledge or make up information.

            Context:
            {context}

            Question: {question}

            Answer:"""
            
            # Call OpenAI
            response = openai.ChatCompletion.create(
                model="gpt-3.5-turbo",
                messages=[
                    {"role": "system", "content": "You are a helpful assistant that only uses provided context."},
                    {"role": "user", "content": system_prompt.format(context=context, question=question)}
                ],
                temperature=0
            )
            
            answer = response.choices[0].message.content
            
            return {
                "answer": answer,
                "source_chunks": chunks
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
                OPTIONAL MATCH (d)-[:HAS_CHUNK]->(c:Chunk)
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
                    MATCH (d:Document {filename: $filename})
                    DETACH DELETE d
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
_simple_rag_instance: Optional[SimpleRAG] = None

def get_simple_rag() -> SimpleRAG:
    """Get or create the singleton Simple RAG instance."""
    global _simple_rag_instance
    if _simple_rag_instance is None:
        _simple_rag_instance = SimpleRAG()
    return _simple_rag_instance

def close_simple_rag():
    """Close the singleton Simple RAG instance."""
    global _simple_rag_instance
    if _simple_rag_instance:
        _simple_rag_instance.close()
        _simple_rag_instance = None
