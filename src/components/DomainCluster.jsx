import React, { useEffect, useRef } from 'react';
import * as d3 from 'd3';
import SkillNode from './SkillNode';

/**
 * DomainCluster: Renders a semantic grouping of skills
 * 
 * Why cluster at this level?
 * - Domains are your natural graph communities
 * - Enables independent force simulations per domain
 * - Visual hierarchy matches conceptual hierarchy
 * 
 * Layout strategy:
 * - Use convex hull for cluster boundary
 * - Force-directed for internal skill positions
 * - Color by domain depth score
 */
const DomainCluster = ({ domain, nodes, onSkillHover, onSkillLeave }) => {
  const clusterRef = useRef(null);
  
  // Compute cluster boundary using convex hull
  const getClusterPath = () => {
    if (nodes.length < 3) return null;
    
    const points = nodes.map(n => [n.x, n.y]);
    const hull = d3.polygonHull(points);
    
    if (!hull) return null;
    
    // Expand hull for padding
    const centroid = d3.polygonCentroid(hull);
    const expandedHull = hull.map(point => {
      const dx = point[0] - centroid[0];
      const dy = point[1] - centroid[1];
      const distance = Math.sqrt(dx * dx + dy * dy);
      const scale = (distance + 40) / distance; // 40px padding
      return [
        centroid[0] + dx * scale,
        centroid[1] + dy * scale
      ];
    });
    
    return `M${expandedHull.map(p => p.join(',')).join('L')}Z`;
  };
  
  // Color scale based on depth
  const depthColor = d3.scaleSequential(d3.interpolateBlues)
    .domain([0, 1]);
  
  useEffect(() => {
    if (!clusterRef.current) return;
    
    // Animate cluster appearance
    d3.select(clusterRef.current)
      .style('opacity', 0)
      .transition()
      .duration(800)
      .delay(Math.random() * 400) // Stagger entrance
      .style('opacity', 1);
  }, []);
  
  const clusterPath = getClusterPath();
  
  return (
    <g ref={clusterRef} className="domain-cluster" data-domain={domain.name}>
      {/* Cluster boundary */}
      {clusterPath && (
        <path
          d={clusterPath}
          fill={depthColor(domain.depth)}
          fillOpacity="0.15"
          stroke={depthColor(domain.depth)}
          strokeWidth="2"
          strokeOpacity="0.5"
          className="cluster-boundary"
        />
      )}
      
      {/* Domain label */}
      <text
        x={d3.mean(nodes, n => n.x)}
        y={d3.min(nodes, n => n.y) - 30}
        textAnchor="middle"
        className="domain-label"
        fontSize="16"
        fontWeight="600"
        fill={depthColor(domain.depth)}
      >
        {domain.name}
        <tspan x={d3.mean(nodes, n => n.x)} dy="18" fontSize="12" opacity="0.7">
          Depth: {domain.depth.toFixed(2)}
        </tspan>
      </text>
      
      {/* Skill nodes */}
      {domain.skills.map((skill, i) => {
        const node = nodes.find(n => n.id === skill.name);
        if (!node) return null;
        
        return (
          <SkillNode
            key={skill.name}
            skill={skill}
            position={{ x: node.x, y: node.y }}
            onHover={onSkillHover}
            onLeave={onSkillLeave}
          />
        );
      })}
    </g>
  );
};

export default DomainCluster;