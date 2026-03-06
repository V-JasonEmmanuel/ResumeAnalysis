
import React, { useState } from 'react';
import axios from 'axios';
import './InterviewBot.css';

const InterviewBot = ({ profileText, role }) => {
    const [questions, setQuestions] = useState([]);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState(null);

    const generateQuestions = async () => {
        setLoading(true);
        setError(null);
        try {
            const response = await axios.post('/api/interview', {
                text: profileText,
                role: role || "Software Engineer"
            });
            setQuestions(response.data.questions);
        } catch (err) {
            setError("Failed to generate questions. AI might be busy.");
        } finally {
            setLoading(false);
        }
    };

    return (
        <div className="interview-bot bento-item">
            <div className="bento-header">
                <span className="bento-icon">🎤</span>
                <h3>AI Interview Bot</h3>
            </div>

            {!questions.length && !loading && (
                <div className="bot-placeholder">
                    <p>Ready to practice? I can generate tailored questions based on this profile.</p>
                    <button onClick={generateQuestions} className="generate-btn">
                        Generate Questions
                    </button>
                </div>
            )}

            {loading && (
                <div className="bot-loading">
                    <div className="spinner"></div>
                    <p>Analyzing profile and preparing questions...</p>
                </div>
            )}

            {error && <div className="bot-error">{error}</div>}

            {questions.length > 0 && !loading && (
                <div className="questions-list">
                    {questions.map((q, i) => (
                        <div key={i} className="question-item">
                            <span className="question-number">Q{i + 1}:</span>
                            <p className="question-text">{q}</p>
                        </div>
                    ))}
                    <button onClick={generateQuestions} className="refresh-btn">
                        Regenerate
                    </button>
                </div>
            )}
        </div>
    );
};

export default InterviewBot;
