import React, { useEffect, useRef } from 'react';
import * as d3 from 'd3';
import './TooltipCard.css';

/**
 * TooltipCard: Rich skill explanation on hover
 * 
 * Why custom tooltips vs browser default?
 * - Rich content: evidence, metrics, relationships
 * - Consistent styling across browsers
 * - Animated appearance
 * - Positioned intelligently (avoids screen edges)
 * 
 * Explainability features:
 * - Shows detection provenance (RAG/embedding/ontology)
 * - Displays supporting evidence
 * - Visualizes graph importance
 * - Links to related skills
 */
const TooltipCard = ({ skill, position }) => {
  const tooltipRef = useRef(null);
  
  useEffect(() => {
    if (!tooltipRef.current) return;
    
    // Smooth fade-in
    d3.select(tooltipRef.current)
      .style('opacity', 0)
      .transition()
      .duration(200)
      .style('opacity', 1);
    
    // Position adjustment to avoid screen edges
    const tooltip = tooltipRef.current;
    const rect = tooltip.getBoundingClientRect();
    
    let adjustedX = position.x + 15;
    let adjustedY = position.y + 15;
    
    if (adjustedX + rect.width > window.innerWidth) {
      adjustedX = position.x - rect.width - 15;
    }
    
    if (adjustedY + rect.height > window.innerHeight) {
      adjustedY = position.y - rect.height - 15;
    }
    
    tooltip.style.left = `${adjustedX}px`;
    tooltip.style.top = `${adjustedY}px`;
  }, [position]);
  
  // Detection method badge
  const methodLabels = {
    rag: 'Extracted from Resume',
    embedding: 'Semantic Match',
    ontology: 'Ontology Classification'
  };
  
  const methodIcons = {
    rag: '📄',
    embedding: '🧠',
    ontology: '🏷️'
  };
  
  return (
    <div ref={tooltipRef} className="tooltip-card">
      {/* Header */}
      <div className="tooltip-header">
        <h3 className="skill-name">{skill.name}</h3>
        <span className="confidence-badge">
          {(skill.confidence * 100).toFixed(0)}% confidence
        </span>
      </div>
      
      {/* Description */}
      {skill.description && (
        <p className="skill-description">{skill.description}</p>
      )}
      
      {/* Detection Method */}
      <div className="detection-section">
        <div className="section-label">Detection Method</div>
        <div className={`method-badge ${skill.detection_method}`}>
          <span className="method-icon">{methodIcons[skill.detection_method]}</span>
          <span className="method-label">{methodLabels[skill.detection_method]}</span>
        </div>
        <div className="detection-source">
          Source: {skill.detection_source?.replace(/_/g, ' ')}
        </div>
      </div>
      
      {/* Graph Importance Metrics */}
      <div className="metrics-section">
        <div className="section-label">Graph Importance</div>
        <div className="metric-grid">
          <div className="metric-item">
            <div className="metric-label">Centrality</div>
            <div className="metric-bar">
              <div 
                className="metric-fill centrality"
                style={{ width: `${skill.centrality * 100}%` }}
              />
            </div>
            <div className="metric-value">{skill.centrality.toFixed(2)}</div>
          </div>
          
          <div className="metric-item">
            <div className="metric-label">Betweenness</div>
            <div className="metric-bar">
              <div 
                className="metric-fill betweenness"
                style={{ width: `${skill.betweenness * 100}%` }}
              />
            </div>
            <div className="metric-value">{skill.betweenness.toFixed(2)}</div>
          </div>
          
          <div className="metric-item">
            <div className="metric-label">Connections</div>
            <div className="metric-connections">{skill.degree}</div>
          </div>
        </div>
      </div>
      
      {/* Evidence */}
      {skill.evidence && skill.evidence.length > 0 && (
        <div className="evidence-section">
          <div className="section-label">Supporting Evidence</div>
          {skill.evidence.slice(0, 2).map((evidence, i) => (
            <div key={i} className="evidence-item">
              <div className="evidence-type">{evidence.type}</div>
              <div className="evidence-content">
                "{evidence.content.substring(0, 100)}..."
              </div>
              <div className="evidence-source">{evidence.section}</div>
            </div>
          ))}
          {skill.evidence.length > 2 && (
            <div className="evidence-more">
              +{skill.evidence.length - 2} more evidence sources
            </div>
          )}
        </div>
      )}
      
      {/* Role Relevance */}
      {skill.role_relevance && (
        <div className="relevance-section">
          <div className="section-label">Role Relevance</div>
          <div className="relevance-content">
            <div className="relevance-score">
              {(skill.role_relevance.relevance_score * 100).toFixed(0)}% match
            </div>
            <div className="relevance-role">{skill.role_relevance.target_role}</div>
            <div className="relevance-reasoning">{skill.role_relevance.reasoning}</div>
          </div>
        </div>
      )}
      
      {/* Related Skills */}
      {skill.related_skills && skill.related_skills.length > 0 && (
        <div className="related-section">
          <div className="section-label">Related Skills</div>
          <div className="related-chips">
            {skill.related_skills.slice(0, 4).map((related, i) => (
              <div key={i} className="related-chip">
                {related.skill_name}
                <span className="relation-type">
                  ({related.relationship?.replace(/_/g, ' ')})
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
      
      {/* Proficiency Indicators */}
      {skill.proficiency_indicators && (
        <div className="proficiency-section">
          <div className="section-label">Proficiency Indicators</div>
          <div className="proficiency-grid">
            {skill.proficiency_indicators.years_experience && (
              <div className="proficiency-item">
                <span className="prof-icon">📅</span>
                {skill.proficiency_indicators.years_experience} years
              </div>
            )}
            {skill.proficiency_indicators.project_count && (
              <div className="proficiency-item">
                <span className="prof-icon">🚀</span>
                {skill.proficiency_indicators.project_count} projects
              </div>
            )}
          </div>
          {skill.proficiency_indicators.depth_signals && (
            <div className="depth-signals">
              {skill.proficiency_indicators.depth_signals.map((signal, i) => (
                <span key={i} className="depth-signal-badge">{signal}</span>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
};

export default TooltipCard;