import React, { useState } from 'react';
import axios from 'axios';

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || '';

const JobMatch = ({ resumeId, resumeFile }) => {
  const [jobDescription, setJobDescription] = useState('');
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [chatQuestion, setChatQuestion] = useState('');
  const [chatHistory, setChatHistory] = useState([]);
  const [chatLoading, setChatLoading] = useState(false);
  const [chatError, setChatError] = useState(null);

  const handleAnalyze = async () => {
    if (!jobDescription.trim()) {
      setError('Please enter a job description');
      return;
    }
    setLoading(true);
    setError(null);
    try {
      let response;
      if (resumeFile) {
        // Use RAG pipeline JD match (works with uploaded PDFs)
        response = await axios.post(`${API_BASE_URL}/api/rag/jd-match`, {
          filename: resumeFile,
          job_description: jobDescription.trim()
        });
      } else {
        // Fallback to Neo4j-based match
        response = await axios.post(`${API_BASE_URL}/api/job-match`, {
          resume_id: resumeId,
          job_description: jobDescription.trim()
        });
      }
      setResult(response.data);
    } catch (err) {
      setError(err.response?.data?.error || 'Analysis failed');
    } finally {
      setLoading(false);
    }
  };
  
  const handleChat = async () => {
    if (!chatQuestion.trim()) {
      setChatError('Please enter a question');
      return;
    }
    setChatLoading(true);
    setChatError(null);
    try {
      let response;
      if (resumeFile) {
        // Use RAG pipeline chat (works with uploaded PDFs)
        response = await axios.post(`${API_BASE_URL}/api/rag-chat`, {
          question: chatQuestion.trim(),
          filename: resumeFile
        });
      } else {
        // Fallback to Neo4j-based chat
        response = await axios.post(`${API_BASE_URL}/api/resume-chat`, {
          resume_id: resumeId,
          question: chatQuestion.trim()
        });
      }
      const newMessage = {
        question: chatQuestion.trim(),
        answer: response.data.answer,
        sources: response.data.source_chunks || []
      };
      setChatHistory(prev => [...prev, newMessage]);
      setChatQuestion('');
    } catch (err) {
      setChatError(err.response?.data?.error || 'Chat failed');
    } finally {
      setChatLoading(false);
    }
  };

  return (
    <div className="job-match">
      <h4>Job Description Sorting & Match</h4>
      <div className="mb-3">
        <label className="form-label">Job Description</label>
        <textarea
          className="form-control"
          rows={6}
          value={jobDescription}
          onChange={(e) => setJobDescription(e.target.value)}
          placeholder="Paste the job description here..."
        />
      </div>
      <button className="btn btn-primary mb-3" onClick={handleAnalyze} disabled={loading}>
        {loading ? 'Analyzing...' : 'Analyze Match'}
      </button>
      {error && <div className="alert alert-danger">{error}</div>}
      {result && (
        <div className="result">
          <h5>Match Score: {result.match_score || 0}%</h5>
          {result.analysis && (
            <div className="mb-2">
              <strong>Analysis:</strong>
              <p>{result.analysis}</p>
            </div>
          )}
          {result.matched_skills && result.matched_skills.length > 0 && (
            <div className="mb-2">
              <strong>Matched Skills ({result.matched_skills.length}):</strong>
              <div className="d-flex flex-wrap gap-1 mt-1">
                {result.matched_skills.map((s, i) => (
                  <span key={i} className="badge bg-success">{s.skill || s}</span>
                ))}
              </div>
            </div>
          )}
          {result.missing_skills && result.missing_skills.length > 0 && (
            <div className="mb-2">
              <strong>Missing Skills ({result.missing_skills.length}):</strong>
              <div className="d-flex flex-wrap gap-1 mt-1">
                {result.missing_skills.map((s, i) => (
                  <span key={i} className="badge bg-warning text-dark">{s.skill || s}</span>
                ))}
              </div>
            </div>
          )}
          {result.strengths && (
            <div className="mb-2">
              <strong>Strengths:</strong>
              <p>{result.strengths}</p>
            </div>
          )}
          {result.gaps && (
            <div className="mb-2">
              <strong>Gaps:</strong>
              <p>{result.gaps}</p>
            </div>
          )}
          {result.recommendation && (
            <div className="mb-2">
              <strong>Recommendation:</strong>
              <p>{result.recommendation}</p>
            </div>
          )}
          {result.evidence && result.evidence.length > 0 && (
            <div>
              <strong>Evidence from Resume:</strong>
              <ul>
                {result.evidence.map((ev, i) => (
                  <li key={i}>
                    <small>
                      <strong>{ev.section}:</strong> {ev.snippet}
                    </small>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}

      <div className="mt-4 p-3 border rounded bg-white">
        <h5>Resume Q&A</h5>
        {chatHistory.length > 0 && (
          <div className="mb-3" style={{ maxHeight: '260px', overflowY: 'auto' }}>
            {chatHistory.map((msg, i) => (
              <div key={i} className="mb-3">
                <div className="p-2 bg-light rounded">
                  <strong>Q:</strong> {msg.question}
                </div>
                <div className="p-2 bg-info bg-opacity-10 rounded mt-1">
                  <strong>A:</strong> {msg.answer}
                </div>
                {msg.sources && msg.sources.length > 0 && (
                  <div className="mt-2 text-muted">
                    <small>Sources: {msg.sources.length} chunks</small>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
        {chatError && <div className="alert alert-danger">{chatError}</div>}
        <div className="d-flex gap-2">
          <input
            type="text"
            className="form-control"
            value={chatQuestion}
            onChange={(e) => setChatQuestion(e.target.value)}
            onKeyPress={(e) => e.key === 'Enter' && handleChat()}
            placeholder="Ask a question about this resume..."
            disabled={chatLoading}
          />
          <button className="btn btn-success" onClick={handleChat} disabled={chatLoading || !chatQuestion.trim()}>
            {chatLoading ? 'Thinking...' : 'Ask'}
          </button>
        </div>
      </div>
    </div>
  );
};

export default JobMatch;
