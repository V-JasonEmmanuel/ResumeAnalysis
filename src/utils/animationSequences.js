import * as d3 from 'd3';

/**
 * T-Shape Animation System
 * 
 * Conceptual Framework:
 * - T-shaped: Strong vertical (depth) + moderate horizontal (breadth)
 * - I-shaped: Strong vertical only (specialist)
 * - Π-shaped: Multiple strong verticals (multi-specialist)
 * - Dash-shaped: Weak vertical, strong horizontal (generalist)
 * 
 * Animation Strategy:
 * - Use spatial transformations to emphasize structure
 * - Sequence: establish baseline → emphasize pattern → return
 * - Duration: 3-4 seconds total (attention span optimal)
 */

export const animateDepth = (svg, nodes, graphData) => {
  /**
   * Depth Animation: Emphasize vertical specialization
   * 
   * Visual Strategy:
   * 1. Identify dominant domain (deepest)
   * 2. Expand it vertically while compressing others
   * 3. Highlight central nodes with glow
   * 4. Darken peripheral skills
   * 
   * Why this works:
   * - Pre-attentive: vertical emphasis = hierarchy/depth
   * - Matches mental model of "going deep"
   * - Contrast makes dominant skills obvious
   */
  
  const dominantDomain = graphData.t_shape.dominant_domain;
  const allSkills = svg.selectAll('.skill-circle');
  const domainClusters = svg.selectAll('.domain-cluster');
  
  // Phase 1: Establish baseline (500ms)
  allSkills
    .transition()
    .duration(500)
    .attr('opacity', 0.3);
  
  // Phase 2: Emphasize dominant domain (1500ms)
  const dominantCluster = domainClusters
    .filter(function() {
      return d3.select(this).attr('data-domain') === dominantDomain;
    });
  
  // Expand vertically
  dominantCluster
    .transition()
    .duration(1500)
    .attr('transform', function() {
      const current = d3.select(this).attr('transform') || 'translate(0,0)';
      return `${current} scale(1, 1.5)`;
    });
  
  // Brighten dominant skills
  dominantCluster.selectAll('.skill-circle')
    .transition()
    .duration(1500)
    .attr('opacity', 1)
    .attr('stroke-width', d => d.__data__.centrality * 6)
    .style('filter', 'drop-shadow(0 0 8px rgba(59, 130, 246, 0.6))');
  
  // Compress other domains
  domainClusters
    .filter(function() {
      return d3.select(this).attr('data-domain') !== dominantDomain;
    })
    .transition()
    .duration(1500)
    .attr('transform', function() {
      const current = d3.select(this).attr('transform') || 'translate(0,0)';
      return `${current} scale(1, 0.6)`;
    })
    .style('opacity', 0.4);
  
  // Phase 3: Hold emphasis (1000ms)
  // No transitions, just hold state
  
  // Phase 4: Return to normal (800ms)
  setTimeout(() => {
    allSkills
      .transition()
      .duration(800)
      .attr('opacity', 1)
      .style('filter', null);
    
    domainClusters
      .transition()
      .duration(800)
      .attr('transform', null)
      .style('opacity', 1);
  }, 3000);
};

export const animateBreadth = (svg, nodes, graphData) => {
  /**
   * Breadth Animation: Emphasize horizontal knowledge span
   * 
   * Visual Strategy:
   * 1. Spread domains horizontally
   * 2. Show cross-domain connections (edges between domains)
   * 3. Pulse bridge skills (high betweenness)
   * 4. De-emphasize deep specialists within domains
   * 
   * Why this works:
   * - Horizontal spread = range/coverage
   * - Connections become visible (usually hidden for clarity)
   * - Bridge skills are the "breadth enablers"
   */
  
  const domainClusters = svg.selectAll('.domain-cluster');
  const allSkills = svg.selectAll('.skill-circle');
  const links = svg.selectAll('.skill-link');
  
  // Phase 1: Spread domains horizontally (1200ms)
  const domainCount = domainClusters.size();
  const spreadFactor = 1.8;
  
  domainClusters.each(function(d, i) {
    const cluster = d3.select(this);
    const offset = (i - domainCount / 2) * 150 * spreadFactor;
    
    cluster
      .transition()
      .duration(1200)
      .attr('transform', `translate(${offset}, 0)`);
  });
  
  // Phase 2: Reveal cross-domain links (1000ms)
  // First, need to determine which links cross domains
  const crossDomainLinks = links.filter(function(d) {
    const sourceNode = nodes.find(n => n.id === d.source.id);
    const targetNode = nodes.find(n => n.id === d.target.id);
    return sourceNode && targetNode && sourceNode.domain !== targetNode.domain;
  });
  
  // Fade non-cross-domain links
  links
    .transition()
    .duration(1000)
    .attr('stroke-opacity', 0.05);
  
  // Emphasize cross-domain links
  crossDomainLinks
    .transition()
    .duration(1000)
    .attr('stroke', '#f59e0b')
    .attr('stroke-width', 3)
    .attr('stroke-opacity', 0.8)
    .style('stroke-dasharray', '5,5')
    .style('animation', 'dash 1s linear infinite');
  
  // Phase 3: Pulse bridge skills (high betweenness) (1500ms)
  allSkills
    .filter(function(d) {
      return d.__data__.betweenness > 0.5; // Bridge skills
    })
    .transition()
    .duration(1500)
    .attr('r', d => d.r * 1.4)
    .attr('fill', '#f59e0b')
    .style('filter', 'drop-shadow(0 0 10px rgba(245, 158, 11, 0.8))');
  
  // De-emphasize other skills
  allSkills
    .filter(function(d) {
      return d.__data__.betweenness <= 0.5;
    })
    .transition()
    .duration(1000)
    .attr('opacity', 0.3);
  
  // Phase 4: Return to normal (1000ms)
  setTimeout(() => {
    domainClusters
      .transition()
      .duration(1000)
      .attr('transform', null);
    
    links
      .transition()
      .duration(1000)
      .attr('stroke', '#999')
      .attr('stroke-width', d => Math.sqrt(d.value || 1))
      .attr('stroke-opacity', 0.3)
      .style('stroke-dasharray', null);
    
    allSkills
      .transition()
      .duration(1000)
      .attr('r', d => d.r)
      .attr('fill', d => d.fill)
      .attr('opacity', 1)
      .style('filter', null);
  }, 3700);
};

export const animateTShapeComparison = (svg, nodes, graphData) => {
  /**
   * Comparative Animation: Show T vs I vs Π vs Dash
   * 
   * This is a meta-animation that helps users understand
   * where they fall on the spectrum.
   * 
   * Sequence:
   * 1. Show idealized I-shape (single tall spike)
   * 2. Morph to T-shape (tall + wide base)
   * 3. Morph to Π-shape (two tall spikes)
   * 4. Morph to Dash-shape (flat, wide)
   * 5. Morph to user's actual shape
   */
  
  const classification = graphData.t_shape.classification;
  
  // Create ghost overlay for comparison
  const comparison = svg.append('g')
    .attr('class', 'comparison-overlay')
    .attr('opacity', 0);
  
  // Define shape templates
  const shapes = {
    'I-shaped': { depths: [1.0], breadths: [0.2] },
    'T-shaped': { depths: [0.9], breadths: [0.7] },
    'Π-shaped': { depths: [0.85, 0.85], breadths: [0.6] },
    'Dash-shaped': { depths: [0.3], breadths: [0.95] }
  };
  
  // Animate through shapes
  let delay = 0;
  ['I-shaped', 'T-shaped', 'Π-shaped', 'Dash-shaped'].forEach(shape => {
    setTimeout(() => {
      drawShapeTemplate(comparison, shapes[shape], shape);
      
      comparison
        .transition()
        .duration(600)
        .attr('opacity', 0.4);
      
      if (shape === classification) {
        // Highlight match
        comparison
          .transition()
          .delay(600)
          .duration(400)
          .attr('opacity', 0.7)
          .style('filter', 'drop-shadow(0 0 15px rgba(34, 197, 94, 0.8))');
      }
    }, delay);
    
    delay += 1500;
  });
  
  // Remove overlay
  setTimeout(() => {
    comparison
      .transition()
      .duration(800)
      .attr('opacity', 0)
      .remove();
  }, delay + 2000);
};

const drawShapeTemplate = (container, shape, label) => {
  /**
   * Helper: Draw idealized shape template
   */
  container.selectAll('*').remove();
  
  // Simple bar chart representation
  const barWidth = 60;
  const spacing = 80;
  const maxHeight = 200;
  
  shape.depths.forEach((depth, i) => {
    container.append('rect')
      .attr('x', i * spacing - barWidth / 2)
      .attr('y', -depth * maxHeight)
      .attr('width', barWidth)
      .attr('height', depth * maxHeight)
      .attr('fill', '#3b82f6')
      .attr('opacity', 0.6);
  });
  
  const breadth = shape.breadths[0];
  container.append('rect')
    .attr('x', -breadth * 150)
    .attr('y', 0)
    .attr('width', breadth * 300)
    .attr('height', 20)
    .attr('fill', '#10b981')
    .attr('opacity', 0.6);
  
  container.append('text')
    .attr('y', -maxHeight - 20)
    .attr('text-anchor', 'middle')
    .attr('font-size', '16')
    .attr('font-weight', '600')
    .attr('fill', '#374151')
    .text(label);
};

// CSS for dash animation
const style = document.createElement('style');
style.textContent = `
  @keyframes dash {
    to {
      stroke-dashoffset: -10;
    }
  }
`;
document.head.appendChild(style);