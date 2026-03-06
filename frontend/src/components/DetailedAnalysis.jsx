
import React from 'react';
import './DetailedAnalysis.css';

const shapeEmoji = (cls) => {
    if (!cls) return '🔷';
    const c = cls.toLowerCase();
    if (c.includes('t-')) return '🟩';
    if (c.includes('i-')) return '🟦';
    if (c.includes('pi')) return '🟪';
    if (c.includes('dash')) return '🟧';
    return '🔷';
};

const DetailedAnalysis = ({ analysis, teammates, type = "individual" }) => {
    if (!analysis) return null;

    return (
        <div className="detailed-analysis bento-item">
            <div className="bento-header">
                <span className="bento-icon">📊</span>
                <h3>AI Career Analysis</h3>
                {type === "team" && <span className="team-type-badge">{analysis.classification}</span>}
            </div>

            <div className="analysis-grid">
                {/* Shape + Role at top */}
                {analysis.shape && (
                    <section className="analysis-section shape-badge-section">
                        <div className="shape-badge-row">
                            <div className="shape-pill">
                                <span className="shape-icon">{shapeEmoji(analysis.shape)}</span>
                                <span className="shape-name">{analysis.shape}</span>
                            </div>
                            {analysis.roleConfidence != null && (
                                <span className="confidence-tag">
                                    {Math.round(analysis.roleConfidence * 100)}% fit
                                </span>
                            )}
                        </div>
                        {analysis.specialization && (
                            <span className="specialization-tag">{analysis.specialization}</span>
                        )}
                    </section>
                )}

                <section className="analysis-section role-fit">
                    <h4><span className="section-icon">🎯</span> Suggested Roles</h4>
                    <p>{analysis.role}</p>
                </section>

                <section className="analysis-section summary">
                    <h4><span className="section-icon">📝</span> Summary</h4>
                    <p>{analysis.summary}</p>
                </section>

                <section className="analysis-section improvements">
                    <h4><span className="section-icon">📈</span> Improvements</h4>
                    <ul>
                        {analysis.improvements?.map((imp, i) => (
                            <li key={i}>{imp}</li>
                        ))}
                    </ul>
                </section>

                {/* Missing Skills */}
                {analysis.missingSkills && analysis.missingSkills.length > 0 && (
                    <section className="analysis-section missing-skills">
                        <h4><span className="section-icon">🔴</span> Skills to Develop</h4>
                        <div className="missing-chips">
                            {analysis.missingSkills.map((skill, i) => {
                                const skillName = typeof skill === 'string' ? skill : (skill.name || skill.domain || 'Unknown');
                                return <span key={i} className="missing-chip">{skillName}</span>;
                            })}
                        </div>
                    </section>
                )}

                {/* Skill Highlights */}
                {analysis.skillHighlights && analysis.skillHighlights.length > 0 && (
                    <section className="analysis-section skill-highlights">
                        <h4><span className="section-icon">⭐</span> Top Skills</h4>
                        <div className="highlight-chips">
                            {analysis.skillHighlights.map((skill, i) => {
                                const skillName = typeof skill === 'string' ? skill : (skill.name || skill.domain || 'Unknown');
                                return <span key={i} className="highlight-chip">{skillName}</span>;
                            })}
                        </div>
                    </section>
                )}

                {type === "team" && teammates && (
                    <section className="analysis-section team-composition">
                        <h4><span className="section-icon">👥</span> Team Roster</h4>
                        <div className="teammate-list">
                            {teammates.map((tm, i) => (
                                <div key={i} className="teammate-pill">
                                    <span className="tm-name">{tm.name}</span>
                                    <span className="tm-role">{tm.role}</span>
                                    {tm.shape && <span className="tm-shape">{tm.shape}</span>}
                                    {tm.specialization && <span className="tm-spec">{tm.specialization}</span>}
                                </div>
                            ))}
                        </div>
                    </section>
                )}
            </div>
        </div>
    );
};

export default DetailedAnalysis;
