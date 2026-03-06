import React, { useState, useCallback } from 'react';
import './JDMatcher.css';

const API_BASE = import.meta.env.VITE_API_BASE_URL || '';

const JDMatcher = ({ resumeSkills = [], onMatchResult }) => {
    const [jdText, setJdText]       = useState('');
    const [loading, setLoading]     = useState(false);
    const [result, setResult]       = useState(null);
    const [error, setError]         = useState(null);

    const analyzeJD = useCallback(async () => {
        if (!jdText.trim()) return;
        setLoading(true);
        setError(null);
        try {
            const res = await fetch(`${API_BASE}/api/jd-match`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    jdText: jdText.trim(),
                    resumeSkills: resumeSkills.map(n => ({
                        name: n.label || n.name || n.id,
                        domain: n.domain || '',
                        confidence: n.confidence || 0
                    }))
                })
            });
            if (!res.ok) throw new Error(`Server error ${res.status}`);
            const data = await res.json();
            setResult(data);
            onMatchResult?.(data);
        } catch (e) {
            setError(e.message);
            setResult(null);
        } finally {
            setLoading(false);
        }
    }, [jdText, resumeSkills, onMatchResult]);

    const clearJD = () => {
        setJdText('');
        setResult(null);
        setError(null);
        onMatchResult?.(null);
    };

    const scoreColor = (score) => {
        if (score >= 75) return '#10b981';
        if (score >= 50) return '#f59e0b';
        return '#ef4444';
    };

    return (
        <div className="jd-matcher">
            <h4>
                <span className="bento-icon">📋</span>
                Job Description Match
            </h4>

            <div className="jd-input-area">
                <textarea
                    value={jdText}
                    onChange={e => setJdText(e.target.value)}
                    placeholder="Paste a job description here to compare against the analyzed resume skills..."
                    rows={4}
                />

                <div className="jd-actions">
                    <button
                        className="jd-analyze-btn"
                        onClick={analyzeJD}
                        disabled={loading || !jdText.trim() || resumeSkills.length === 0}
                    >
                        {loading ? 'Matching...' : 'Match Skills'}
                    </button>
                    {result && (
                        <button className="jd-clear-btn" onClick={clearJD}>
                            Clear
                        </button>
                    )}
                </div>
            </div>

            {error && <p style={{ color: '#f87171', fontSize: 12, margin: 0 }}>{error}</p>}

            {result && (
                <>
                    {/* Score bar */}
                    <div className="jd-score-bar">
                        <span className="jd-score-label">Match</span>
                        <div className="jd-score-track">
                            <div
                                className="jd-score-fill"
                                style={{
                                    width: `${result.matchScore}%`,
                                    background: scoreColor(result.matchScore)
                                }}
                            />
                        </div>
                        <span className="jd-score-value" style={{ color: scoreColor(result.matchScore) }}>
                            {result.matchScore}%
                        </span>
                    </div>

                    {/* Matched skills */}
                    {result.matchedSkills?.length > 0 && (
                        <div className="jd-skills-section">
                            <h5>Matched ({result.matchedSkills.length})</h5>
                            <div className="jd-skill-chips">
                                {result.matchedSkills.map((s, i) => (
                                    <span key={i} className="jd-chip matched">{s.name}</span>
                                ))}
                            </div>
                        </div>
                    )}

                    {/* Missing skills */}
                    {result.missingSkills?.length > 0 && (
                        <div className="jd-skills-section">
                            <h5>Missing ({result.missingSkills.length})</h5>
                            <div className="jd-skill-chips">
                                {result.missingSkills.map((s, i) => (
                                    <span key={i} className="jd-chip missing">{s.name}</span>
                                ))}
                            </div>
                        </div>
                    )}

                    {/* All required */}
                    {result.requiredSkills?.length > 0 && (
                        <div className="jd-skills-section">
                            <h5>Required by JD ({result.requiredSkills.length})</h5>
                            <div className="jd-skill-chips">
                                {result.requiredSkills.map((s, i) => (
                                    <span key={i} className="jd-chip required">{s.name}</span>
                                ))}
                            </div>
                        </div>
                    )}
                </>
            )}
        </div>
    );
};

export default JDMatcher;
