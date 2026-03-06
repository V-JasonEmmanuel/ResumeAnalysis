import React, { useState, useEffect, useCallback } from 'react';
import { useNeo4jData } from './hooks/useNeo4jData';
import { useAnimation, ANIMATION_TYPE } from './hooks/useAnimation';
import { setupAPILogger } from './utils/apiLogger';
import TShapeCanvas from './components/TShapeCanvas';
import ResumeSelector from './components/ResumeSelector';
import LocalFileUpload from './components/LocalFileUpload';
import AnimationControls from './components/AnimationControls';
import MetricsOverlay from './components/MetricsOverlay';
import LoadingState from './components/LoadingState';
import ErrorState from './components/ErrorState';
import InterviewBot from './components/InterviewBot';
import DetailedAnalysis from './components/DetailedAnalysis';
import JDMatcher from './components/JDMatcher';
import JobMatch from './components/JobMatch';
import RAGFlow from './components/RAGFlow';
import './App.css';

/**
 * App Component
 * Main application orchestrating the T-shape skill visualization
 */
const App = () => {
    // State management
    const [selectedResumeId, setSelectedResumeId] = useState(null);
    const [localData, setLocalData] = useState(null);
    const [teamData, setTeamData] = useState(null);
    const [jdMatchResult, setJdMatchResult] = useState(null);
    const [activeResumeFile, setActiveResumeFile] = useState(null);
    // Custom hooks for data and animation
    const { data: neoData, loading: neoLoading, error: neoError } = useNeo4jData(selectedResumeId);
    const {
        animationType,
        animationPayload,
        progress: animationProgress,
        startAnimation: triggerAnimation,
        resetAnimation,
        isRunning: isAnimating
    } = useAnimation();

    // Setup API logger for debugging 404 errors
    useEffect(() => {
        if (process.env.NODE_ENV === 'development') {
            setupAPILogger();
        }
    }, []);

    // Determine current active data
    const activeData = teamData || localData || neoData;
    const isTeamMode = !!teamData;
    // Only show loading if we're actually trying to load data (have a resumeId selected)
    const isLoading = neoLoading && selectedResumeId !== null;
    const error = neoError;

    // Handlers
    const handleResumeSelect = (id) => {
        setLocalData(null);
        setTeamData(null);
        setSelectedResumeId(id);
        resetAnimation();
    };

    const handleLocalData = (data) => {
        setSelectedResumeId(null);
        setTeamData(null);
        setLocalData({
            ...data,
            classification: data.metrics?.classification || 'Unknown'
        });
        resetAnimation();
    };

    const handleTeamData = (data) => {
        setSelectedResumeId(null);
        setLocalData(null);
        setTeamData({
            ...data,
            classification: data.metrics?.classification || 'Unknown'
        });
        resetAnimation();
    };

    const clearActiveData = () => {
        setLocalData(null);
        setTeamData(null);
        setSelectedResumeId(null);
        setJdMatchResult(null);
        setActiveResumeFile(null);
    };

    const handleJDMatch = useCallback((result) => {
        setJdMatchResult(result);
    }, []);

    // No auto-loading of default resume — user uploads or selects manually

    // Disabled automatic comparison animation - let user choose via buttons
    // useEffect(() => {
    //     if (!activeData?.metrics?.classification) {
    //         return;
    //     }
    //     const shapeMap = {
    //         'T-shaped': 'T',
    //         'I-shaped': 'I',
    //         'Pi-shaped': 'Pi'
    //     };
    //     const shape = shapeMap[activeData.metrics.classification];
    //     if (shape) {
    //         triggerAnimation(ANIMATION_TYPE.COMPARISON, 1800, shape);
    //     }
    // }, [activeData?.metrics?.classification, triggerAnimation]);

    return (
        <div className="app-container">
            <header className="app-header">
                <h1>Zensar</h1>
                <div className="header-actions">
                    {activeData && (localData || teamData) && (
                        <button className="clear-btn" onClick={clearActiveData}>
                            Close {teamData ? "Team" : "Local"} View
                        </button>
                    )}
                </div>
            </header>

            <main className="app-main">
                {isLoading && <LoadingState message="Analyzing skill patterns..." />}
                {error && <ErrorState message={error} onRetry={() => handleResumeSelect(selectedResumeId)} />}

                {!isLoading && !error && (
                    <div className="bento-grid">
                        <div className="bento-item area-upload">
                            <div className="bento-header">
                                <span className="bento-icon">📁</span>
                                <h3>Data Source</h3>
                            </div>
                            <ResumeSelector onResumeChange={handleResumeSelect} selectedResumeId={selectedResumeId} />
                            <LocalFileUpload
                                onDataLoaded={handleLocalData}
                                onTeamLoaded={handleTeamData}
                                onLoading={() => { }}
                                onError={(msg) => alert(msg)}
                                onResumeFileReady={(filename) => setActiveResumeFile(filename)}
                            />
                        </div>

                        {activeData ? (
                            <>
                                <div className="bento-item area-stats">
                                    <MetricsOverlay metrics={activeData.metrics} />
                                </div>

                                <div className="bento-item area-jd">
                                    <JDMatcher
                                        resumeSkills={(activeData.nodes || []).filter(n => n.type !== 'root' && n.type !== 'domain')}
                                        onMatchResult={handleJDMatch}
                                    />
                                </div>

                                <div className="bento-item area-detailed">
                                    <DetailedAnalysis
                                        analysis={activeData.analysis}
                                        teammates={activeData.teammates}
                                        type={isTeamMode ? "team" : "individual"}
                                    />
                                </div>

                                <div className="bento-item area-viz">
                                    <TShapeCanvas
                                        data={activeData}
                                        animationType={animationType}
                                        animationPayload={animationPayload}
                                        animationProgress={animationProgress}
                                        jdMatchResult={jdMatchResult}
                                        dimensions={{ width: 1400, height: 600 }}
                                    />
                                    <div className="viz-controls-overlay">
                                        <AnimationControls
                                            onAnimationStart={triggerAnimation}
                                            isAnimating={isAnimating}
                                            currentType={animationType}
                                        />
                                    </div>
                                </div>

                                <div className="bento-item area-interview">
                                    <InterviewBot
                                        profileText={(activeData.nodes || []).map(n => n.label).join(', ')}
                                        role={activeData.analysis?.role}
                                    />
                                </div>

                                <div className="bento-item area-rag">
                                    <RAGFlow activeResumeFile={activeResumeFile} />
                                </div>

                                <div className="bento-item area-chat">
                                    {(selectedResumeId || activeResumeFile) ? (
                                        <JobMatch resumeId={selectedResumeId} resumeFile={activeResumeFile} />
                                    ) : (
                                        <div className="chat-placeholder">
                                            <div className="bento-header">
                                                <span className="bento-icon">📊</span>
                                                <h3>Job Match</h3>
                                            </div>
                                            <p>Upload a resume to analyze against a job description.</p>
                                        </div>
                                    )}
                                </div>
                            </>
                        ) : (
                            <div className="bento-item area-empty">
                                <div className="empty-state">
                                    <div className="empty-icon">📂</div>
                                    <h3>No Skill Data Selected</h3>
                                    <p>Choose a resume from the dropdown above or upload a PDF to visualize T-shape skills.</p>
                                </div>
                            </div>
                        )}
                    </div>
                )}
            </main>

            <footer className="app-footer">
                <p>Powered by Neo4j & HuggingFace Entity Model</p>
            </footer>
        </div>
    );
};

export default App;
