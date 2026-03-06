/**
 * TooltipCard Component
 * Rich explainable AI tooltip displaying comprehensive skill information
 * 
 * Design rationale:
 * - Shows all relevant skill data in a scannable format
 * - Provides evidence and confidence scores for transparency
 * - Displays graph metrics for technical users
 * - Uses glassmorphism effect for modern aesthetic
 */

import React from 'react';
import './TooltipCard.css';

const TooltipCard = ({ data, position, isVisible }) => {
    if (!data || !isVisible) {
        return null;
    }

    const {
        label,
        domain,
        confidence,
        detectionMethod,
        evidence,
        graphMetrics,
        roleRelevance
    } = data;

    return (
        <div
            className={`tooltip-card ${isVisible ? 'visible' : ''}`}
            style={{
                left: `${position.x}px`,
                top: `${position.y}px`
            }}
        >
            <div className="tooltip-header">
                <h3 className="tooltip-title">{label}</h3>
                <span className="tooltip-domain">{domain}</span>
            </div>

            <div className="tooltip-section">
                <div className="tooltip-label">Confidence Score</div>
                <div className="confidence-bar-container">
                    <div
                        className="confidence-bar-fill"
                        style={{ width: `${(confidence || 0) * 100}%` }}
                    />
                    <span className="confidence-value">{((confidence || 0) * 100).toFixed(1)}%</span>
                </div>
            </div>

            {detectionMethod && (
                <div className="tooltip-section">
                    <div className="tooltip-label">Detection Method</div>
                    <span className="detection-badge">{detectionMethod}</span>
                </div>
            )}

            {evidence && evidence.length > 0 && (
                <div className="tooltip-section">
                    <div className="tooltip-label">Evidence</div>
                    <ul className="evidence-list">
                        {evidence.slice(0, 3).map((item, index) => (
                            <li key={index} className="evidence-item">{item}</li>
                        ))}
                    </ul>
                </div>
            )}

            {graphMetrics && (
                <div className="tooltip-section">
                    <div className="tooltip-label">Graph Metrics</div>
                    <div className="metrics-grid">
                        {graphMetrics.centrality !== undefined && (
                            <div className="metric-item">
                                <span className="metric-name">Centrality</span>
                                <span className="metric-value">{graphMetrics.centrality?.toFixed(2) || 'N/A'}</span>
                            </div>
                        )}
                        {graphMetrics.clustering !== undefined && (
                            <div className="metric-item">
                                <span className="metric-name">Clustering</span>
                                <span className="metric-value">{graphMetrics.clustering?.toFixed(2) || 'N/A'}</span>
                            </div>
                        )}
                        {graphMetrics.pageRank !== undefined && (
                            <div className="metric-item">
                                <span className="metric-name">PageRank</span>
                                <span className="metric-value">{graphMetrics.pageRank?.toFixed(2) || 'N/A'}</span>
                            </div>
                        )}
                    </div>
                </div>
            )}

            {roleRelevance !== undefined && (
                <div className="tooltip-section">
                    <div className="tooltip-label">Role Relevance</div>
                    <div className="relevance-bar-container">
                        <div
                            className="relevance-bar-fill"
                            style={{ width: `${(roleRelevance || 0) * 100}%` }}
                        />
                        <span className="relevance-value">{((roleRelevance || 0) * 100).toFixed(1)}%</span>
                    </div>
                </div>
            )}
        </div>
    );
};

export default TooltipCard;
