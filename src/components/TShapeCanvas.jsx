import React, { useEffect, useRef, useState } from 'react';
import * as d3 from 'd3';
import { useGraphLayout } from '../hooks/useGraphLayout';
import { useNeo4jData } from '../hooks/useNeo4jData';
import DomainCluster from './DomainCluster';
import TooltipCard from './TooltipCard';

/**
 * TShapeCanvas: Root visualization component
 * 
 * Responsibilities:
 * - SVG container management
 * - Zoom/pan behavior
 * - Global coordinate system
 * - Animation orchestration
 * 
 * Why SVG over Canvas?
 * - DOM-based: easier debugging, accessibility
 * - CSS styling: themeable without redraw
 * - React integration: can mix D3 and React rendering
 */
const TShapeCanvas = ({ resumeId, animationMode = null }) => {
  const svgRef = useRef(null);
  const containerRef = useRef(null);
  
  // State management
  const [dimensions, setDimensions] = useState({ width: 1200, height: 800 });
  const [hoveredSkill, setHoveredSkill] = useState(null);
  const [tooltipPosition, setTooltipPosition] = useState({ x: 0, y: 0 });
  
  // Custom hooks for data and layout
  const { graphData, loading, error } = useNeo4jData(resumeId);
  const { nodes, links, simulation } = useGraphLayout(graphData, dimensions);
  
  // Responsive sizing
  useEffect(() => {
    const handleResize = () => {
      if (containerRef.current) {
        const { width, height } = containerRef.current.getBoundingClientRect();
        setDimensions({ width, height });
      }
    };
    
    window.addEventListener('resize', handleResize);
    handleResize();
    return () => window.removeEventListener('resize', handleResize);
  }, []);
  
  // D3 zoom behavior setup
  useEffect(() => {
    if (!svgRef.current) return;
    
    const svg = d3.select(svgRef.current);
    const g = svg.select('.canvas-group');
    
    const zoom = d3.zoom()
      .scaleExtent([0.3, 3])
      .on('zoom', (event) => {
        g.attr('transform', event.transform);
      });
    
    svg.call(zoom);
    
    // Initial transform: center the graph
    const initialTransform = d3.zoomIdentity
      .translate(dimensions.width / 2, dimensions.height / 2)
      .scale(0.8);
    
    svg.call(zoom.transform, initialTransform);
  }, [dimensions]);
  
  // Animation trigger
  useEffect(() => {
    if (!animationMode || !svgRef.current) return;
    
    const svg = d3.select(svgRef.current);
    
    if (animationMode === 'depth') {
      animateDepth(svg, nodes, graphData);
    } else if (animationMode === 'breadth') {
      animateBreadth(svg, nodes, graphData);
    }
  }, [animationMode, nodes, graphData]);
  
  // Hover handlers
  const handleSkillHover = (skill, event) => {
    setHoveredSkill(skill);
    setTooltipPosition({
      x: event.clientX,
      y: event.clientY
    });
  };
  
  const handleSkillLeave = () => {
    setHoveredSkill(null);
  };
  
  if (loading) return <div className="loading-state">Computing graph layout...</div>;
  if (error) return <div className="error-state">Error: {error.message}</div>;
  
  return (
    <div ref={containerRef} className="t-shape-canvas-container">
      <svg
        ref={svgRef}
        width={dimensions.width}
        height={dimensions.height}
        className="t-shape-canvas"
      >
        {/* Background grid for depth perception */}
        <defs>
          <pattern id="grid" width="40" height="40" patternUnits="userSpaceOnUse">
            <path
              d="M 40 0 L 0 0 0 40"
              fill="none"
              stroke="#e0e0e0"
              strokeWidth="0.5"
              opacity="0.3"
            />
          </pattern>
        </defs>
        
        <rect width="100%" height="100%" fill="url(#grid)" />
        
        {/* Main rendering group (transformed by zoom) */}
        <g className="canvas-group">
          {/* Links layer */}
          <g className="links-layer">
            {links.map((link, i) => (
              <line
                key={`link-${i}`}
                className="skill-link"
                stroke="#999"
                strokeOpacity="0.3"
                strokeWidth={Math.sqrt(link.value || 1)}
              />
            ))}
          </g>
          
          {/* Domain clusters */}
          <g className="domains-layer">
            {graphData.domains.map((domain, i) => (
              <DomainCluster
                key={domain.name}
                domain={domain}
                nodes={nodes.filter(n => n.domain === domain.name)}
                onSkillHover={handleSkillHover}
                onSkillLeave={handleSkillLeave}
              />
            ))}
          </g>
        </g>
      </svg>
      
      {/* Tooltip overlay (not transformed by zoom) */}
      {hoveredSkill && (
        <TooltipCard
          skill={hoveredSkill}
          position={tooltipPosition}
        />
      )}
      
      {/* T-shape metrics overlay */}
      <div className="metrics-overlay">
        <div className="metric">
          <span className="label">Depth Score:</span>
          <span className="value">{graphData.t_shape.depth_score.toFixed(2)}</span>
        </div>
        <div className="metric">
          <span className="label">Breadth Score:</span>
          <span className="value">{graphData.t_shape.breadth_score.toFixed(2)}</span>
        </div>
        <div className="metric classification">
          <span className="label">Classification:</span>
          <span className={`value ${graphData.t_shape.classification}`}>
            {graphData.t_shape.classification}
          </span>
        </div>
      </div>
    </div>
  );
};

export default TShapeCanvas;