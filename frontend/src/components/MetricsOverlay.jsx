/**
 * MetricsOverlay Component
 * Floating overlay displaying key T-shape metrics
 */

import React from 'react';
import { getClassificationColor } from '../utils/colorUtils';
import './MetricsOverlay.css';

const SKILL_MODEL_DESCRIPTIONS = {
    'I-shaped': {
        title: 'I-Shaped (Deep Specialist)',
        description: 'Represents a person with deep expertise and skills in a single, narrow area. "An inch wide and a mile deep."'
    },
    'T-shaped': {
        title: 'T-Shaped (Generalized Specialist)',
        description: 'Deep expertise in one specific area, combined with the ability to collaborate across disciplines and apply broad foundational knowledge.'
    },
    'Pi-shaped': {
        title: 'Pi-Shaped (Multi-Specialist)',
        description: 'Deep expertise in two or more distinct areas, combined with a broad foundational knowledge. Able to bridge different disciplines.'
    },
    'Collaborative Team Profile': {
        title: 'Collaborative Team Profile',
        description: 'Aggregated view of team expertise. Shows combined depth and breadth across all members, highlighting organizational strengths and knowledge gaps.'
    },
    'Unknown': {
        title: 'Generalist',
        description: 'Diverse skill set without a clearly defined specialization or breadth profile as of yet.'
    }
};

const MetricsOverlay = ({ metrics }) => {
    if (!metrics) {
        return null;
    }

    const {
        depthScore,
        breadthScore,
        resumeScore,
        classification,
        domainStats
    } = metrics;

    const classificationColor = getClassificationColor(classification);

    return (
        <div className="metrics-overlay">
            <h3 className="metrics-title">Shape Metrics</h3>

            <div className="metric-row">
                <span className="metric-label">Depth Score</span>
                <span className="metric-score depth-score">
                    {depthScore?.toFixed(1) || '0.0'} / 10
                </span>
            </div>

            <div className="metric-row">
                <span className="metric-label">Breadth Score</span>
                <span className="metric-score breadth-score">
                    {breadthScore || 0}
                </span>
            </div>

            <div className="metric-row">
                <span className="metric-label">Classification</span>
                <span
                    className="classification-badge"
                    style={{ backgroundColor: classificationColor }}
                >
                    {classification || 'Unknown'}
                </span>
            </div>

            <div className="metric-row">
                <span className="metric-label">Resume Score</span>
                <span className="metric-score">
                    {resumeScore !== undefined ? `${resumeScore}` : 'N/A'}
                </span>
            </div>

            <div className="metrics-description">
                <h4 className="description-title">
                    {SKILL_MODEL_DESCRIPTIONS[classification]?.title || SKILL_MODEL_DESCRIPTIONS['Unknown'].title}
                </h4>
                <p className="description-text">
                    {SKILL_MODEL_DESCRIPTIONS[classification]?.description || SKILL_MODEL_DESCRIPTIONS['Unknown'].description}
                </p>
            </div>

            {domainStats && domainStats.length > 0 && (
                <>
                    <div className="metrics-divider" />
                    <div className="domain-stats">
                        <div className="domain-stats-header">Domain Coverage</div>
                        {domainStats.slice(0, 5).map((stat, index) => (
                            <div key={index} className="domain-stat-row">
                                <span className="domain-name">{stat.domain}</span>
                                <span className="domain-confidence">
                                    {(stat.confidence * 100).toFixed(0)}%
                                </span>
                            </div>
                        ))}
                    </div>
                </>
            )}
        </div>
    );
};

export default MetricsOverlay;
