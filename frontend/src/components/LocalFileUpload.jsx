import React, { useState, useRef } from 'react';
import axios from 'axios';
import './LocalFileUpload.css';

const LocalFileUpload = ({ onDataLoaded, onTeamLoaded, onError, onLoading, onResumeFileReady }) => {
    const [dragActive, setDragActive] = useState(false);
    const [isTeamMode, setIsTeamMode] = useState(false);
    const [isSaving, setIsSaving] = useState(false);
    const [lastProcessedData, setLastProcessedData] = useState(null);
    const [progress, setProgress] = useState(0);
    const [isLoading, setIsLoading] = useState(false);
    const inputRef = useRef(null);
    const progressIntervalRef = useRef(null);

    const handleDrag = (e) => {
        e.preventDefault();
        e.stopPropagation();
        if (e.type === "dragenter" || e.type === "dragover") {
            setDragActive(true);
        } else if (e.type === "dragleave") {
            setDragActive(false);
        }
    };

    const handleDrop = (e) => {
        e.preventDefault();
        e.stopPropagation();
        setDragActive(false);
        if (e.dataTransfer.files && e.dataTransfer.files[0]) {
            handleFiles(e.dataTransfer.files);
        }
    };

    const handleChange = (e) => {
        e.preventDefault();
        if (e.target.files && e.target.files[0]) {
            handleFiles(e.target.files);
        }
    };

    const handleFiles = async (files) => {
        setIsLoading(true);
        setProgress(0);
        onLoading(true);
        setLastProcessedData(null);

        // Start simulated progress
        progressIntervalRef.current = setInterval(() => {
            setProgress(prev => {
                if (prev >= 90) {
                    clearInterval(progressIntervalRef.current);
                    return 90;
                }
                return prev + Math.random() * 5;
            });
        }, 300);

        const formData = new FormData();
        if (isTeamMode) {
            Array.from(files).forEach(file => formData.append('files', file));
        } else {
            formData.append('file', files[0]);
        }

        try {
            const isJson = files[0].name.toLowerCase().endsWith('.json');
            let endpoint;
            if (isTeamMode) {
                endpoint = '/api/team-analysis';
            } else if (isJson) {
                endpoint = '/api/process-10k';
            } else {
                endpoint = '/api/process-standalone';
            }

            const response = await axios.post(endpoint, formData, {
                headers: { 'Content-Type': 'multipart/form-data' }
            });

            setProgress(100);
            setTimeout(() => {
                if (isTeamMode) {
                    onTeamLoaded(response.data);
                } else {
                    setLastProcessedData(response.data);
                    onDataLoaded(response.data);
                }
            }, 500);

            // Also ingest the PDF into the RAG pipeline for chat & JD matching
            const isPdf = files[0].name.toLowerCase().endsWith('.pdf');
            if (!isTeamMode && isPdf) {
                try {
                    const ragFormData = new FormData();
                    ragFormData.append('file', files[0]);
                    const ragResp = await axios.post('/api/rag-upload', ragFormData, {
                        headers: { 'Content-Type': 'multipart/form-data' }
                    });
                    const docId = ragResp.data?.document_id || files[0].name;
                    if (onResumeFileReady) onResumeFileReady(docId);
                    console.log(`RAG ingest complete: ${docId} (${ragResp.data?.chunk_count} chunks)`);
                } catch (ragErr) {
                    console.warn('RAG auto-ingest failed (chat/JD match may be limited):', ragErr);
                }
            }
        } catch (err) {
            const message = err.response?.data?.message || err.message || "Upload failed";
            onError(message);
            console.error("Upload error:", err);
        } finally {
            clearInterval(progressIntervalRef.current);
            setTimeout(() => {
                setIsLoading(false);
                onLoading(false);
            }, 1000);
        }
    };

    const saveToDatabase = async () => {
        if (!lastProcessedData) return;

        setIsSaving(true);
        try {
            await axios.post('/api/save-processed', lastProcessedData);
            alert("Resume successfully saved to Neo4j!");
        } catch (err) {
            alert("Failed to save: " + (err.response?.data?.message || err.message));
        } finally {
            setIsSaving(false);
        }
    };

    const onButtonClick = () => {
        inputRef.current.click();
    };

    return (
        <div className="local-file-upload-container">
            <div className="upload-header">
                <label className="mode-toggle">
                    <input
                        type="checkbox"
                        checked={isTeamMode}
                        onChange={() => setIsTeamMode(!isTeamMode)}
                    />
                    <span className="toggle-label">{isTeamMode ? "Team Analysis Mode" : "Single Resume Mode"}</span>
                </label>
            </div>

            <div
                className={`local-file-upload ${dragActive ? "drag-active" : ""} ${isTeamMode ? "team-mode" : ""}`}
                onDragEnter={handleDrag}
                onDragLeave={handleDrag}
                onDragOver={handleDrag}
                onDrop={handleDrop}
                onClick={onButtonClick}
            >
                <input
                    ref={inputRef}
                    type="file"
                    className="file-input-hidden"
                    multiple={isTeamMode}
                    onChange={handleChange}
                    accept=".pdf,.json"
                />

                <div className="upload-content">
                    <div className="upload-icon">
                        {isTeamMode ? "👥" : "📄"}
                    </div>
                    <p>
                        {isTeamMode
                            ? "Drag and drop multiple resumes here"
                            : "Drag and drop a resume PDF or 10-K JSON here"}
                    </p>
                    <button className="browse-button" type="button">
                        Browse Files
                    </button>
                </div>
            </div>

            {isLoading && (
                <div className="upload-progress-overlay">
                    <div className="progress-bar-container">
                        <div
                            className="progress-bar-fill"
                            style={{ width: `${progress}%` }}
                        ></div>
                    </div>
                    <div className="progress-text">
                        {progress < 100 ? `Analyzing Resume: ${Math.round(progress)}%` : "Analysis Complete!"}
                    </div>
                </div>
            )}

            {lastProcessedData && !isTeamMode && (
                <button
                    className="save-button"
                    onClick={(e) => { e.stopPropagation(); saveToDatabase(); }}
                    disabled={isSaving}
                >
                    {isSaving ? "Saving..." : "💾 Save to Neo4j Database"}
                </button>
            )}
        </div>
    );
};

export default LocalFileUpload;
