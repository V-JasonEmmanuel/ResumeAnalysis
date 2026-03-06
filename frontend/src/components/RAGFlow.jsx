import React, { useState, useEffect } from 'react';
import axios from 'axios';

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || '';

const RAGFlow = ({ activeResumeFile }) => {
  const [documents, setDocuments] = useState([]);
  const [selectedFile, setSelectedFile] = useState(null);
  const [activeDocument, setActiveDocument] = useState('');
  const [question, setQuestion] = useState('');
  const [chatHistory, setChatHistory] = useState([]);
  const [loading, setLoading] = useState(false);
  const [uploadLoading, setUploadLoading] = useState(false);
  const [error, setError] = useState(null);

  // Load documents on component mount
  useEffect(() => {
    loadDocuments();
  }, []);

  // Auto-select the active resume file when it changes
  useEffect(() => {
    if (activeResumeFile) {
      setActiveDocument(activeResumeFile);
    }
  }, [activeResumeFile]);

  const loadDocuments = async () => {
    try {
      const response = await axios.get(`${API_BASE_URL}/api/rag-documents`);
      setDocuments(response.data.documents || []);
    } catch (err) {
      console.error('Failed to load documents:', err);
    }
  };

  const handleFileSelect = (e) => {
    setSelectedFile(e.target.files[0]);
    setError(null);
  };

  const handleUpload = async () => {
    if (!selectedFile) {
      setError('Please select a PDF file');
      return;
    }

    setUploadLoading(true);
    setError(null);

    const formData = new FormData();
    formData.append('file', selectedFile);

    try {
      const response = await axios.post(`${API_BASE_URL}/api/rag-upload`, formData, {
        headers: { 'Content-Type': 'multipart/form-data' }
      });
      
      setUploadLoading(false);
      setSelectedFile(null);
      if (response.data?.document_id) {
        setActiveDocument(response.data.document_id);
      }
      loadDocuments(); // Refresh document list
      
      // Clear file input
      document.getElementById('pdf-upload').value = '';
      
      const chunkCount = response.data?.chunk_count ?? 0;
      alert(`Document processed with ${chunkCount} chunks`);
    } catch (err) {
      setUploadLoading(false);
      setError(err.response?.data?.error || 'Upload failed');
    }
  };

  const handleAsk = async () => {
    if (!question.trim()) {
      setError('Please enter a question');
      return;
    }

    setLoading(true);
    setError(null);

    try {
      const response = await axios.post(`${API_BASE_URL}/api/rag-chat`, {
        question: question.trim(),
        filename: activeDocument || undefined
      });

      const newMessage = {
        question: question.trim(),
        answer: response.data.answer,
        sources: response.data.source_chunks || []
      };

      setChatHistory(prev => [...prev, newMessage]);
      setQuestion('');
    } catch (err) {
      setError(err.response?.data?.error || 'Failed to get answer');
    } finally {
      setLoading(false);
    }
  };

  const handleDelete = async (filename) => {
    if (!window.confirm(`Delete document "${filename}"?`)) {
      return;
    }

    try {
      await axios.delete(`${API_BASE_URL}/api/rag-delete`, {
        data: { filename }
      });
      loadDocuments(); // Refresh document list
    } catch (err) {
      setError(err.response?.data?.error || 'Failed to delete document');
    }
  };

  return (
    <div className="rag-flow">
      <h3>Resume RAG Chat</h3>
      
      <div className="upload-section">
        <h5>Upload PDF Document</h5>
        <div className="d-flex gap-2 mb-2">
          <input
            id="pdf-upload"
            type="file"
            accept=".pdf"
            onChange={handleFileSelect}
            className="form-control"
          />
          <button
            className="btn btn-primary"
            onClick={handleUpload}
            disabled={uploadLoading || !selectedFile}
          >
            {uploadLoading ? 'Processing...' : 'Upload & Process'}
          </button>
        </div>
        {error && <div className="alert alert-danger mt-2">{error}</div>}
      </div>

      {documents.length > 0 && (
        <div className="documents-section">
          <h5>Processed Documents</h5>
          <div className="list-group">
            {documents.map((doc, index) => (
              <div
                key={index}
                className={`list-group-item d-flex justify-content-between align-items-center ${activeDocument === doc.filename ? 'list-group-item-primary' : ''}`}
              >
                <div>
                  <strong>{doc.filename}</strong>
                  <br />
                  <small className="text-muted">
                    {doc.chunk_count} chunks • Uploaded {new Date(doc.uploaded_at).toLocaleString()}
                  </small>
                </div>
                <div className="d-flex gap-2">
                  <button
                    className={`btn btn-sm ${activeDocument === doc.filename ? 'btn-primary' : 'btn-outline-primary'}`}
                    onClick={() => setActiveDocument(doc.filename)}
                  >
                    {activeDocument === doc.filename ? 'Selected' : 'Use'}
                  </button>
                  <button
                    className="btn btn-sm btn-outline-danger"
                    onClick={() => handleDelete(doc.filename)}
                  >
                    Delete
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="chat-section">
        <h5>Ask Questions</h5>
        {activeDocument && (
          <div className="text-muted mb-2">
            Asking about: <strong>{activeDocument}</strong>
          </div>
        )}
        
        {/* Chat History */}
        {chatHistory.length > 0 && (
          <div className="chat-history mb-3" style={{ maxHeight: '300px', overflowY: 'auto' }}>
            {chatHistory.map((msg, index) => (
              <div key={index} className="mb-3">
                <div className="question p-2 bg-light rounded">
                  <strong>Q:</strong> {msg.question}
                </div>
                <div className="answer p-2 bg-info bg-opacity-10 rounded mt-1">
                  <strong>A:</strong> {msg.answer}
                </div>
                {msg.sources && msg.sources.length > 0 && (
                  <div className="sources mt-2">
                    <small className="text-muted">
                      <strong>Sources:</strong> {msg.sources.length} chunks retrieved
                    </small>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}

        {/* Question Input */}
        <div className="d-flex gap-2">
          <input
            type="text"
            className="form-control"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyPress={(e) => e.key === 'Enter' && handleAsk()}
            placeholder="Ask a question about your documents..."
            disabled={loading}
          />
          <button
            className="btn btn-success"
            onClick={handleAsk}
            disabled={loading || !question.trim()}
          >
            {loading ? 'Thinking...' : 'Ask'}
          </button>
        </div>
      </div>
    </div>
  );
};

export default RAGFlow;
