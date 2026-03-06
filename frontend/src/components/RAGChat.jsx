import React, { useState } from 'react';
import axios from 'axios';
import './RAGChat.css';

const RAGChat = ({ filename }) => {
    const [question, setQuestion] = useState('');
    const [messages, setMessages] = useState([]);
    const [isLoading, setIsLoading] = useState(false);

    const handleSend = async () => {
        if (!question.trim()) return;

        const userMessage = { role: 'user', content: question };
        setMessages(prev => [...prev, userMessage]);
        setIsLoading(true);
        setQuestion('');

        try {
            const response = await axios.post('/api/chat', {
                question: question,
                filename: filename
            });

            const botMessage = { role: 'bot', content: response.data.answer };
            setMessages(prev => [...prev, botMessage]);
        } catch (error) {
            console.error("Chat error:", error);
            const errorMessage = { role: 'bot', content: "Error: Failed to get answer. Make sure the backend RAG manager is running." };
            setMessages(prev => [...prev, errorMessage]);
        } finally {
            setIsLoading(false);
        }
    };

    return (
        <div className="rag-chat-container">
            <div className="rag-chat-header">
                <h3>Ask AI about {filename}</h3>
                <span className="rag-badge">RAG Mode</span>
            </div>

            <div className="rag-chat-messages">
                {messages.length === 0 && (
                    <div className="chat-empty">
                        Ask a question about the 10-K document (e.g., "What are the risk factors?")
                    </div>
                )}
                {messages.map((msg, i) => (
                    <div key={i} className={`chat-message ${msg.role}`}>
                        <div className="message-bubble">{msg.content}</div>
                    </div>
                ))}
                {isLoading && <div className="chat-message bot loading">Analyzing document...</div>}
            </div>

            <div className="rag-chat-input">
                <input
                    type="text"
                    value={question}
                    onChange={(e) => setQuestion(e.target.value)}
                    onKeyPress={(e) => e.key === 'Enter' && handleSend()}
                    placeholder="Type your question..."
                    disabled={isLoading}
                />
                <button onClick={handleSend} disabled={isLoading || !question.trim()}>
                    Send
                </button>
            </div>
        </div>
    );
};

export default RAGChat;
