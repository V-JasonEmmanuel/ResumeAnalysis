import React, { useEffect, useRef } from 'react';
import * as d3 from 'd3';

/**
 * SkillNode: Atomic skill representation
 * 
 * Visual encoding:
 * - Radius: confidence score (larger = higher confidence)
 * - Stroke width: centrality (thicker = more central)
 * - Fill intensity: combination of confidence + centrality
 * 
 * Why these mappings?
 * - Pre-attentive: user perceives importance without reading
 * - Consistent with graph theory: central nodes are visually prominent
 * - Scalable: works with 10 or 100 skills
 */
const SkillNode = ({ skill, position, onHover, onLeave }) => {
  const nodeRef = useRef(null);
  
  // Visual encoding scales
  const radiusScale = d3.scaleSqrt()
    .domain([0, 1])
    .range([8, 24]); // Min/max radius
  
  const strokeScale = d3.scaleLinear()
    .domain([0, 1])
    .range([1, 4]);
  
  const radius = radiusScale(skill.confidence);
  const strokeWidth = strokeScale(skill.centrality);
  
  // Color based on detection method
  const methodColors = {
    rag: '#2563eb',      // Blue: extracted by RAG
    embedding: '#7c3aed', // Purple: semantic similarity
    ontology: '#059669'   // Green: ontology match
  };
  
  const fillColor = methodColors[skill.detection_method] || '#6b7280';
  
  useEffect(() => {
    if (!nodeRef.current) return;
    
    const node = d3.select(nodeRef.current);
    
    // Entrance animation
    node
      .attr('r', 0)
      .attr('opacity', 0)
      .transition()
      .duration(600)
      .delay(Math.random() * 300)
      .attr('r', radius)
      .attr('opacity', 1);
    
    // Pulse animation for high-centrality nodes
    if (skill.centrality > 0.7) {
      node
        .transition()
        .duration(2000)
        .ease(d3.easeSinInOut)
        .attr('r', radius * 1.1)
        .transition()
        .duration(2000)
        .ease(d3.easeSinInOut)
        .attr('r', radius)
        .on('end', function repeat() {
          d3.select(this)
            .transition()
            .duration(2000)
            .ease(d3.easeSinInOut)
            .attr('r', radius * 1.1)
            .transition()
            .duration(2000)
            .ease(d3.easeSinInOut)
            .attr('r', radius)
            .on('end', repeat);
        });
    }
  }, [radius, skill.centrality]);
  
  const handleMouseEnter = (event) => {
    // Scale up on hover
    d3.select(nodeRef.current)
      .transition()
      .duration(200)
      .attr('r', radius * 1.3)
      .attr('stroke-width', strokeWidth * 1.5);
    
    onHover(skill, event);
  };
  
  const handleMouseLeave = () => {
    // Scale back
    d3.select(nodeRef.current)
      .transition()
      .duration(200)
      .attr('r', radius)
      .attr('stroke-width', strokeWidth);
    
    onLeave();
  };
  
  return (
    <g className="skill-node" transform={`translate(${position.x},${position.y})`}>
      {/* Glow effect for high-confidence skills */}
      {skill.confidence > 0.8 && (
        <circle
          r={radius + 4}
          fill={fillColor}
          opacity="0.2"
          className="skill-glow"
        />
      )}
      
      {/* Main node circle */}
      <circle
        ref={nodeRef}
        r={radius}
        fill={fillColor}
        fillOpacity="0.8"
        stroke={fillColor}
        strokeWidth={strokeWidth}
        strokeOpacity="1"
        className="skill-circle"
        onMouseEnter={handleMouseEnter}
        onMouseLeave={handleMouseLeave}
        style={{ cursor: 'pointer' }}
      />
      
      {/* Skill label */}
      <text
        y={radius + 16}
        textAnchor="middle"
        fontSize="11"
        fill="#374151"
        pointerEvents="none"
        className="skill-label"
      >
        {skill.name}
      </text>
    </g>
  );
};

export default SkillNode;