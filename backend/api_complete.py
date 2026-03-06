"""
Complete RAG API with OpenAI Integration
PDF → Chunks → OpenAI RAG
"""

import os
import sys
import json
import uuid
import logging
from datetime import datetime
from typing import List, Dict, Any, Optional
from flask import Flask, request, jsonify
from flask_cors import CORS
from werkzeug.utils import secure_filename
from PyPDF2 import PdfReader
import openai

# Configure logging first
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Load environment variables from .env file
try:
    from dotenv import load_dotenv
    env_path = os.path.join(os.path.dirname(__file__), '..', '.env')
    load_dotenv(env_path)
    logger.info(f"Loaded .env from: {env_path}")
except ImportError:
    logger.warning("python-dotenv not installed, using system environment variables")
except Exception as e:
    logger.warning(f"Could not load .env file: {e}")

# Initialize Flask
app = Flask(__name__)
CORS(app)

# Configure file uploads
UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), 'uploads')
ALLOWED_EXTENSIONS = {'pdf'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB

os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# Load OpenAI configuration
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-3.5-turbo")

if OPENAI_API_KEY:
    openai.api_key = OPENAI_API_KEY
    logger.info("OpenAI API key configured")
else:
    logger.warning("OpenAI API key not found in environment")


class SimpleTextSplitter:
    """Simple text splitter for chunking PDF content"""
    def __init__(self, chunk_size=1000, chunk_overlap=200):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
    
    def split_text(self, text: str) -> List[str]:
        """Split text into overlapping chunks"""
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


class DocumentStore:
    """In-memory document storage with metadata"""
    def __init__(self):
        self.documents = {}
        self.text_splitter = SimpleTextSplitter()
    
    def extract_text_from_pdf(self, pdf_path: str) -> Dict[str, Any]:
        """Extract text and metadata from PDF"""
        try:
            reader = PdfReader(pdf_path)
            full_text = ""
            
            for page in reader.pages:
                page_text = page.extract_text()
                if page_text.strip():
                    full_text += page_text + "\n"
            
            return {
                "filename": os.path.basename(pdf_path),
                "text": full_text.strip(),
                "pages": len(reader.pages),
                "upload_date": datetime.now().isoformat()
            }
        except Exception as e:
            logger.error(f"PDF extraction failed: {e}")
            raise
    
    def process_pdf(self, pdf_path: str) -> str:
        """Process PDF into chunks and store"""
        document = self.extract_text_from_pdf(pdf_path)
        chunks = self.text_splitter.split_text(document["text"])
        
        document_id = str(uuid.uuid4())
        
        self.documents[document_id] = {
            "id": document_id,
            "filename": document["filename"],
            "pages": document["pages"],
            "upload_date": document["upload_date"],
            "chunks": chunks,
            "full_text": document["text"]
        }
        
        logger.info(f"Processed {document['filename']} into {len(chunks)} chunks")
        return document_id
    
    def search_chunks(self, query: str, document_id: str = None, limit: int = 5) -> List[Dict[str, Any]]:
        """Search for relevant chunks using keyword matching"""
        query_lower = query.lower()
        results = []
        
        docs_to_search = [document_id] if document_id and document_id in self.documents else list(self.documents.keys())
        
        for doc_id in docs_to_search:
            if doc_id not in self.documents:
                continue
                
            doc = self.documents[doc_id]
            for i, chunk in enumerate(doc["chunks"]):
                if query_lower in chunk.lower():
                    results.append({
                        "chunk_index": i,
                        "text": chunk,
                        "document_id": doc_id,
                        "filename": doc["filename"]
                    })
                    if len(results) >= limit:
                        return results
        
        return results
    
    def ask_question(self, question: str, document_id: str = None) -> Dict[str, Any]:
        """Answer question using OpenAI and retrieved chunks"""
        try:
            if not OPENAI_API_KEY:
                return {
                    "answer": "OpenAI API key not configured. Please set OPENAI_API_KEY in .env file.",
                    "source_chunks": []
                }
            
            # Retrieve relevant chunks
            chunks = self.search_chunks(question, document_id, limit=5)
            
            if not chunks:
                return {
                    "answer": "I couldn't find relevant information in the documents to answer your question.",
                    "source_chunks": []
                }
            
            # Build context from chunks
            context = "\n\n---\n\n".join([
                f"From {c['filename']} (chunk {c['chunk_index']}):\n{c['text']}" 
                for c in chunks
            ])
            
            # Create strict prompt to prevent hallucinations
            prompt = f"""You are a helpful assistant that answers questions based ONLY on the provided context.

IMPORTANT INSTRUCTIONS:
1. Use ONLY the information from the provided context
2. If the context doesn't contain the answer, say "I don't have enough information to answer this question based on the uploaded documents."
3. Do not use any external knowledge or make up information
4. Cite specific parts of the context when possible
5. Be concise and accurate

CONTEXT:
{context}

QUESTION: {question}

ANSWER:"""
            
            # Call OpenAI
            response = openai.ChatCompletion.create(
                model=OPENAI_MODEL,
                messages=[
                    {"role": "system", "content": "You are a helpful assistant that only uses provided context."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0,
                max_tokens=1000
            )
            
            answer = response.choices[0].message.content
            
            # Prepare source chunks for display
            source_chunks = [
                {
                    "text": c["text"][:300] + "..." if len(c["text"]) > 300 else c["text"],
                    "filename": c["filename"],
                    "chunk_index": c["chunk_index"]
                }
                for c in chunks
            ]
            
            return {
                "answer": answer,
                "source_chunks": source_chunks
            }
            
        except Exception as e:
            logger.error(f"Question answering failed: {e}")
            return {
                "answer": f"Sorry, I encountered an error: {str(e)}",
                "source_chunks": []
            }
    
    def list_documents(self) -> List[Dict[str, Any]]:
        """List all processed documents"""
        return [
            {
                "id": doc_id,
                "filename": doc["filename"],
                "pages": doc["pages"],
                "upload_date": doc["upload_date"],
                "chunk_count": len(doc["chunks"])
            }
            for doc_id, doc in self.documents.items()
        ]
    
    def get_document(self, document_id: str) -> Optional[Dict[str, Any]]:
        """Get a specific document by ID"""
        return self.documents.get(document_id)
    
    def delete_document(self, document_id: str) -> bool:
        """Delete a document"""
        if document_id in self.documents:
            del self.documents[document_id]
            logger.info(f"Deleted document {document_id}")
            return True
        return False


# Global document store instance
doc_store = DocumentStore()


def allowed_file(filename):
    """Check if file extension is allowed"""
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


# ============================================
# API Routes
# ============================================

@app.route('/api/health', methods=['GET'])
def health():
    """Health check endpoint"""
    return jsonify({
        "status": "healthy",
        "service": "rag-api",
        "openai_configured": bool(OPENAI_API_KEY),
        "timestamp": datetime.now().isoformat()
    }), 200


@app.route('/api/resumes', methods=['GET'])
def get_resumes():
    """Get list of documents (for compatibility with frontend)"""
    logger.info("Resumes endpoint called")
    return jsonify(doc_store.list_documents()), 200


@app.route('/api/rag-documents', methods=['GET'])
def rag_documents():
    """Get list of RAG processed documents"""
    logger.info("RAG documents endpoint called")
    return jsonify({
        "documents": doc_store.list_documents()
    }), 200


@app.route('/api/rag-upload', methods=['POST'])
def rag_upload():
    """Upload and process PDF for RAG"""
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
        
        # Process PDF
        document_id = doc_store.process_pdf(filepath)
        
        # Clean up uploaded file
        try:
            os.remove(filepath)
        except:
            pass
        
        doc = doc_store.get_document(document_id)
        
        return jsonify({
            "status": "success",
            "document_id": document_id,
            "filename": doc["filename"],
            "pages": doc["pages"],
            "chunk_count": len(doc["chunks"]),
            "message": f"Document processed into {len(doc['chunks'])} chunks"
        }), 200
        
    except Exception as e:
        logger.error(f"Upload error: {str(e)}")
        return jsonify({"error": "Upload failed", "message": str(e)}), 500


@app.route('/api/rag-chat', methods=['POST'])
def rag_chat():
    """Chat with documents using RAG"""
    try:
        data = request.get_json() or {}
        question = data.get('question', '').strip()
        document_id = data.get('document_id') or data.get('filename')  # Support both formats
        
        if not question:
            return jsonify({"error": "Question is required"}), 400
        
        # If document_id looks like a filename, try to find the actual document
        if document_id and document_id not in doc_store.documents:
            # Try to find by filename
            for doc_id, doc in doc_store.documents.items():
                if doc["filename"] == document_id:
                    document_id = doc_id
                    break
        
        result = doc_store.ask_question(question, document_id)
        
        return jsonify(result), 200
        
    except Exception as e:
        logger.error(f"Chat error: {str(e)}")
        return jsonify({"error": "Chat failed", "message": str(e)}), 500


@app.route('/api/rag-delete', methods=['DELETE'])
def rag_delete():
    """Delete a processed document"""
    try:
        data = request.get_json() or {}
        document_id = data.get('document_id') or data.get('filename')
        
        if not document_id:
            return jsonify({"error": "Document ID or filename is required"}), 400
        
        # Try to find by filename if not found by ID
        if document_id not in doc_store.documents:
            for doc_id, doc in doc_store.documents.items():
                if doc["filename"] == document_id:
                    document_id = doc_id
                    break
        
        success = doc_store.delete_document(document_id)
        
        if success:
            return jsonify({"status": "success", "message": f"Document deleted"}), 200
        else:
            return jsonify({"error": "Document not found"}), 404
            
    except Exception as e:
        logger.error(f"Delete error: {str(e)}")
        return jsonify({"error": "Delete failed", "message": str(e)}), 500


@app.route('/api/process-standalone', methods=['POST'])
def process_standalone():
    """Process resume in standalone mode (for compatibility)"""
    try:
        # This is a compatibility endpoint that processes a resume
        # but doesn't store it permanently in Neo4j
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
        
        # Process PDF
        document_id = doc_store.process_pdf(filepath)
        doc = doc_store.get_document(document_id)
        
        # Generate mock analysis (in real implementation, this would use NLP)
        analysis = {
            "candidate_name": filename.replace('.pdf', ''),
            "suggested_roles": ["Software Engineer", "Data Analyst"],
            "t_shape": {
                "breadth": ["Communication", "Problem Solving", "Teamwork"],
                "depth": ["Python", "JavaScript", "Data Analysis"]
            },
            "skill_gaps": ["Leadership", "Project Management"],
            "strengths": ["Technical Skills", "Analytical Thinking"]
        }
        
        # Clean up
        try:
            os.remove(filepath)
        except:
            pass
        
        return jsonify({
            "status": "success",
            "document_id": document_id,
            "analysis": analysis,
            "message": "Resume processed successfully"
        }), 200
        
    except Exception as e:
        logger.error(f"Process standalone error: {str(e)}")
        return jsonify({"error": "Processing failed", "message": str(e)}), 500


@app.route('/api/graph/<resume_id>', methods=['GET'])
def get_graph(resume_id):
    """Get graph visualization data (mock for compatibility)"""
    return jsonify({
        "nodes": [
            {"id": "root", "label": resume_id, "type": "resume"}
        ],
        "edges": []
    }), 200


@app.route('/api/metrics/<resume_id>', methods=['GET'])
def get_metrics(resume_id):
    """Get document metrics (mock for compatibility)"""
    doc = doc_store.get_document(resume_id)
    
    if doc:
        return jsonify({
            "metrics": {
                "total_chunks": len(doc["chunks"]),
                "total_pages": doc["pages"],
                "upload_date": doc["upload_date"]
            },
            "classification": "Generalist"
        }), 200
    else:
        return jsonify({
            "metrics": {},
            "classification": "Unknown"
        }), 200


# ============================================
# Main Entry Point
# ============================================

if __name__ == '__main__':
    port = int(os.getenv("FLASK_PORT", 5001))
    logger.info(f"Starting RAG API on 127.0.0.1:{port}")
    logger.info(f"OpenAI API: {'Configured' if OPENAI_API_KEY else 'NOT CONFIGURED'}")
    app.run(host='127.0.0.1', port=port, debug=False)
