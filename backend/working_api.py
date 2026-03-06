from flask import Flask, jsonify, request
from flask_cors import CORS
import os
from werkzeug.utils import secure_filename

app = Flask(__name__)
CORS(app)

# Configure uploads
UPLOAD_FOLDER = 'uploads'
ALLOWED_EXTENSIONS = {'pdf'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# Mock storage
documents = {}

@app.route('/api/resumes', methods=['GET'])
def get_resumes():
    print("RESUMES ENDPOINT CALLED!")
    return jsonify([]), 200

@app.route('/api/rag-documents', methods=['GET'])
def rag_documents():
    return jsonify({"documents": []}), 200

@app.route('/api/rag-upload', methods=['POST'])
def rag_upload():
    return jsonify({"status": "success", "message": "Upload endpoint working"}), 200

@app.route('/api/rag-chat', methods=['POST'])
def rag_chat():
    return jsonify({"answer": "Chat endpoint working", "source_chunks": []}), 200

@app.route('/api/rag-delete', methods=['DELETE'])
def rag_delete():
    return jsonify({"status": "success", "message": "Delete endpoint working"}), 200

@app.route('/api/process-standalone', methods=['POST'])
def process_standalone():
    return jsonify({"status": "success", "message": "Process standalone working"}), 200

@app.route('/api/health', methods=['GET'])
def health():
    return jsonify({"status": "healthy", "service": "minimal-rag", "database": "mock"}), 200

@app.route('/api/graph/<resume_id>', methods=['GET'])
def get_graph(resume_id):
    return jsonify({"nodes": [], "edges": []}), 200

@app.route('/api/metrics/<resume_id>', methods=['GET'])
def get_metrics(resume_id):
    return jsonify({"metrics": {}, "classification": "Generalist"}), 200

if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5001, debug=False)
