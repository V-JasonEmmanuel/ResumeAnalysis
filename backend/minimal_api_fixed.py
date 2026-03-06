"""
Minimal API for RAG Flow - Just the essentials
PDF → Chunks → OpenAI RAG (no Neo4j for now)
"""

import os
import json
import uuid
import logging
from datetime import datetime
from typing import List, Dict, Any
from flask import Flask, request, jsonify
from flask_cors import CORS
from werkzeug.utils import secure_filename
from PyPDF2 import PdfReader
import openai

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize Flask
app = Flask(__name__)
CORS(app)

# Configure file uploads
UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), 'uploads')
ALLOWED_EXTENSIONS = {'pdf'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB

os.makedirs(UPLOAD_FOLDER, exist_ok=True)

class SimpleTextSplitter:
    """Simple text splitter"""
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

class MinimalRAG:
    def __init__(self):
        """Initialize with OpenAI only"""
        self.openai_api_key = os.getenv("OPENAI_API_KEY")
        if not self.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY not set in environment")
        
        openai.api_key = self.openai_api_key
        self.text_splitter = SimpleTextSplitter()
        self.documents = {}  # Simple in-memory storage
        
        logger.info("Minimal RAG initialized")

    def extract_text_from_pdf(self, pdf_path: str) -> Dict[str, Any]:
        """Extract text from PDF"""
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
                "pages": len(reader.pages)
            }
        except Exception as e:
            logger.error(f"PDF extraction failed: {e}")
            raise

    def process_pdf(self, pdf_path: str) -> str:
        """Process PDF into chunks"""
        document = self.extract_text_from_pdf(pdf_path)
        chunks = self.text_splitter.split_text(document["text"])
        
        # Store in memory
        self.documents[document["filename"]] = {
            "chunks": chunks,
            "metadata": document
        }
        
        logger.info(f"Processed {document['filename']} into {len(chunks)} chunks")
        return document["filename"]

    def search_chunks(self, question: str, filename: str = None, limit: int = 5) -> List[str]:
        """Simple keyword search in chunks"""
        question_lower = question.lower()
        results = []
        
        docs_to_search = [filename] if filename else self.documents.keys()
        
        for doc_name in docs_to_search:
            if doc_name not in self.documents:
                continue
                
            for chunk in self.documents[doc_name]["chunks"]:
                if question_lower in chunk.lower():
                    results.append(chunk)
                    if len(results) >= limit:
                        return results
        
        return results

    def ask_question(self, question: str, filename: str = None) -> Dict[str, Any]:
        """Answer question using retrieved chunks"""
        try:
            # Retrieve relevant chunks
            chunks = self.search_chunks(question, filename, limit=5)
            
            if not chunks:
                return {
                    "answer": "I don't have enough information to answer this question.",
                    "source_chunks": []
                }
            
            # Build context
            context = "\n\n---\n\n".join([f"Document chunk:\n{chunk}" for chunk in chunks])
            
            # Create strict prompt
            prompt = f"""You are a helpful assistant. Use ONLY the following context to answer the question. 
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
                    {"role": "user", "content": prompt}
                ],
                temperature=0
            )
            
            answer = response.choices[0].message.content
            
            return {
                "answer": answer,
                "source_chunks": [{"text": chunk[:300] + "..." if len(chunk) > 300 else chunk} for chunk in chunks]
            }
            
        except Exception as e:
            logger.error(f"Question answering failed: {e}")
            return {
                "answer": "Sorry, I encountered an error processing your question.",
                "source_chunks": []
            }

    def list_documents(self) -> List[Dict[str, Any]]:
        """List all processed documents"""
        return [
            {
                "filename": filename,
                "chunk_count": len(data["chunks"]),
                "pages": data["metadata"]["pages"]
            }
            for filename, data in self.documents.items()
        ]

    def delete_document(self, filename: str) -> bool:
        """Delete a document"""
        if filename in self.documents:
            del self.documents[filename]
            logger.info(f"Deleted document {filename}")
            return True
        return False

# Global instance
rag_instance = None

def get_rag():
    global rag_instance
    if rag_instance is None:
        rag_instance = MinimalRAG()
    return rag_instance

def allowed_file(filename):
    """Check if file extension is allowed"""
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# API Routes
@app.route('/api/rag-upload', methods=['POST'])
def rag_upload():
    """Upload and process PDF"""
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
        rag = get_rag()
        document_id = rag.process_pdf(filepath)
        
        # Clean up
        os.remove(filepath)
        
        return jsonify({
            "status": "success",
            "document_id": document_id,
            "message": f"Document processed into {rag.list_documents()[0]['chunk_count'] if rag.list_documents() else 0} chunks"
        }), 200
        
    except Exception as e:
        logger.error(f"Upload error: {str(e)}")
        return jsonify({"error": "Upload failed", "message": str(e)}), 500

@app.route('/api/rag-chat', methods=['POST'])
def rag_chat():
    """Chat with documents"""
    try:
        data = request.get_json() or {}
        question = data.get('question', '').strip()
        filename = data.get('filename')
        
        if not question:
            return jsonify({"error": "Question is required"}), 400
        
        rag = get_rag()
        result = rag.ask_question(question, filename)
        
        return jsonify(result), 200
        
    except Exception as e:
        logger.error(f"Chat error: {str(e)}")
        return jsonify({"error": "Chat failed", "message": str(e)}), 500

@app.route('/api/rag-documents', methods=['GET'])
def rag_documents():
    """List documents"""
    try:
        rag = get_rag()
        documents = rag.list_documents()
        return jsonify({"documents": documents}), 200
    except Exception as e:
        logger.error(f"List documents error: {str(e)}")
        return jsonify({"error": "Failed to list documents", "message": str(e)}), 500

@app.route('/api/rag-delete', methods=['DELETE'])
def rag_delete():
    """Delete document"""
    try:
        data = request.get_json() or {}
        filename = data.get('filename')
        
        if not filename:
            return jsonify({"error": "Filename is required"}), 400
        
        rag = get_rag()
        success = rag.delete_document(filename)
        
        if success:
            return jsonify({"status": "success", "message": f"Document {filename} deleted"}), 200
        else:
            return jsonify({"error": "Document not found"}), 404
            
    except Exception as e:
        logger.error(f"Delete error: {str(e)}")
        return jsonify({"error": "Delete failed", "message": str(e)}), 500

# Compatibility endpoints for frontend
@app.route('/api/resumes', methods=['GET'])
def get_resumes():
    """Mock resumes endpoint for frontend compatibility"""
    print("RESUMES ENDPOINT CALLED!")
    return jsonify([]), 200

@app.route('/api/graph/<resume_id>', methods=['GET'])
def get_graph(resume_id):
    """Mock graph endpoint for frontend compatibility"""
    return jsonify({"nodes": [], "edges": []}), 200

@app.route('/api/metrics/<resume_id>', methods=['GET'])
def get_metrics(resume_id):
    """Mock metrics endpoint for frontend compatibility"""
    return jsonify({"metrics": {}, "classification": "Generalist"}), 200

@app.route('/api/job-match', methods=['POST'])
def job_match():
    """Mock job match endpoint for frontend compatibility"""
    return jsonify({"error": "Job match not available in minimal mode"}), 501

@app.route('/api/health', methods=['GET'])
def health():
    """Health check"""
    return jsonify({"status": "healthy", "service": "minimal-rag"}), 200

if __name__ == '__main__':
    port = int(os.getenv("FLASK_PORT", 5000))
    logger.info(f"Starting Minimal RAG API on 127.0.0.1:{port}")
    app.run(host='127.0.0.1', port=port, debug=False)
