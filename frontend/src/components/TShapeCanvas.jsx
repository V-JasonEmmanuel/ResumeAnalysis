/**
 * TShapeCanvas Component
 * Main D3 visualization container implementing force-directed graph with T-shape animations
 * 
 * Design rationale:
 * - Uses D3 force simulation for natural graph layout
 * - Implements convex hull clustering for domain boundaries
 * - Supports zoom/pan for exploration
 * - Integrates animation system for T-shape demonstrations
 * - Provides interactive tooltips with explainable AI information
 */

import React, { useRef, useEffect, useState } from 'react';
import * as d3 from 'd3';
import { useGraphLayout, useZoom } from '../hooks/useGraphLayout';
import { useTooltip } from '../hooks/useTooltip';
import { buildSkillHierarchy } from '../utils/graphTransforms';
import { getDomainColor, getNodeRadius, getEdgeOpacity } from '../utils/colorUtils';
import { getAnimationSequence } from '../utils/animationSequences';
import TooltipCard from './TooltipCard';
import './TShapeCanvas.css';

const TShapeCanvas = ({
    data,
    animationType,
    animationPayload,
    animationProgress,
    jdMatchResult,
    dimensions = { width: 1400, height: 900 }
}) => {
    const svgRef = useRef(null);
    const gRef = useRef(null);
    const originalNodesRef = useRef([]);
    const treePositionsRef = useRef([]);

    // State for animated node positions
    const [displayNodes, setDisplayNodes] = useState([]);

    // Tooltip management
    const {
        tooltipData,
        tooltipPosition,
        isVisible: tooltipVisible,
        showTooltip,
        hideTooltip
    } = useTooltip();

    // For the tree layout, we transform the flat data into a hierarchy
    const [treeData, setTreeData] = useState(null);

    useEffect(() => {
        if (data) {
            const hierarchy = buildSkillHierarchy(data, data.name || "Resume Root", data.classification || 'Generalist');
            setTreeData(hierarchy);
        }
    }, [data]);

    // Force-directed layout (Kept for potential animations, but tree layout will override positions)
    const { layoutNodes, layoutEdges, restart } = useGraphLayout(
        data?.nodes || [],
        data?.edges || [],
        dimensions,
        {
            linkDistance: 100,
            linkStrength: 0.4,
            chargeStrength: -2000,
            collideRadius: 85,
            domainClusterStrength: 0.5
        }
    );

    // Zoom behavior
    const { transform, resetZoom } = useZoom(svgRef, {
        scaleExtent: [0.1, 4]
    });

    // Compute radial tree positions once and persist them
    useEffect(() => {
        if (!data || !treeData) { setDisplayNodes([]); return; }

        const root = d3.hierarchy(treeData);
        d3.tree().size([2 * Math.PI, Math.min(dimensions.width, dimensions.height) / 2 - 100])(root);

        const treeNodes = root.descendants().map(d => {
            const angle = d.x - Math.PI / 2;
            const radius = d.y;
            return {
                ...d.data,
                x: dimensions.width / 2 + radius * Math.cos(angle),
                y: dimensions.height / 2 + radius * Math.sin(angle),
                depth: d.depth
            };
        });

        originalNodesRef.current = treeNodes;   // save for reset
        treePositionsRef.current = treeNodes;
        setDisplayNodes(treeNodes);             // show radial by default
    }, [data, treeData, dimensions]);

    // Run animations OVER the current displayNodes (not from scratch)
    useEffect(() => {
        if (!animationType || !data) return;

        // Always start from original tree positions, not from displayNodes
        const source = originalNodesRef.current && originalNodesRef.current.length > 0 
            ? originalNodesRef.current 
            : displayNodes;
        
        if (!source || source.length === 0) return;

        const animationFn = getAnimationSequence(animationType);
        let animated;

        if (animationType === 'reset') {
            animated = animationFn(source, originalNodesRef.current, animationProgress);
        } else if (animationType === 'comparison') {
            animated = animationFn(source, animationPayload || 'T', animationProgress, dimensions);
        } else {
            animated = animationFn(source, data.metrics || {}, animationProgress, dimensions);
        }

        if (animated && animated.length > 0) setDisplayNodes(animated);
    }, [animationType, animationProgress, data, animationPayload, dimensions]);

    // Render visualization
    useEffect(() => {
        // Use displayNodes from state, as it's updated by the previous useEffect
        // and is the source of truth for what should be rendered.
        // Adding it to dependencies ensures this effect re-runs when nodes change.
        if (!svgRef.current || !gRef.current || displayNodes.length === 0) {
            return;
        }

        const svg = d3.select(svgRef.current);
        const g = d3.select(gRef.current);

        // Apply zoom transform
        g.attr('transform', transform);

        // Calculate domain hulls (organic blobs) with balanced padding
        // const hulls = calculateDomainHulls(displayNodes, 55); // Removed for tree layout

        // Render blobs as containers
        const hullsGroup = g.select('.hulls-group');
        hullsGroup.selectAll('.domain-hull').remove(); // Clear hulls
        // const hullSelection = hullsGroup
        //     .selectAll('.domain-hull')
        //     .data(hulls, d => d.domain);

        // hullSelection
        //     .join('path')
        //     .attr('class', 'domain-hull')
        //     .attr('d', d => {
        //         if (d.hull.length < 3) return '';
        //         const points = d.hull.map(p => [p.x, p.y]);
        //         return d3.line().curve(d3.curveCatmullRomClosed)(points);
        //     })
        //     .attr('fill', '#f3f4f6') // Soft grey background like in reference
        //     .attr('fill-opacity', 0.9)
        //     .attr('stroke', d => getDomainColor(d.domain))
        //     .attr('stroke-width', 2)
        //     .attr('stroke-opacity', 0.3);

        // Render domain labels
        const labelsGroup = g.select('.labels-group');
        labelsGroup.selectAll('.domain-label').remove(); // Clear labels
        // const labelSelection = labelsGroup
        //     .selectAll('.domain-label')
        //     .data(hulls, d => d.domain);

        // labelSelection
        //     .join('text')
        //     .attr('class', 'domain-label')
        //     .attr('x', d => polygonCentroid(d.hull).x)
        //     .attr('y', d => {
        //         const hullTop = Math.min(...d.hull.map(p => p.y));
        //         return hullTop - 30; // Strictly above the organic container
        //     })
        //     .attr('text-anchor', 'middle')
        //     .attr('dominant-baseline', 'bottom')
        //     .style('fill', d => getDomainColor(d.domain))
        //     .style('font-size', '24px') // Larger and clearer
        //     .style('font-weight', '900')
        //     .style('text-shadow', '0 2px 6px rgba(255,255,255,1)')
        //     .text(d => d.domain);

        // Render links using tree hierarchy
        const edgesGroup = g.select('.edges-group');

        // Optimize: Create a map for quick node lookups
        const nodeMap = new Map(displayNodes.map(n => [n.id, n]));

        // Build links from hierarchy if treeData is ready
        let links = [];
        if (treeData) {
            const root = d3.hierarchy(treeData);
            d3.tree().size([2 * Math.PI, Math.min(dimensions.width, dimensions.height) / 2 - 100])(root);
            links = root.links().map(l => {
                const source = nodeMap.get(l.source.data.id);
                const target = nodeMap.get(l.target.data.id);
                return { source, target, type: 'hierarchy' };
            }).filter(l => l.source && l.target);

            // Add explicit graph edges (semantic/ownership)
            if (data.edges) {
                const graphEdges = data.edges.map(e => ({
                    source: nodeMap.get(e.source),
                    target: nodeMap.get(e.target),
                    type: e.type,
                    weight: e.weight
                })).filter(l => l.source && l.target);
                links = links.concat(graphEdges);
            }
        }
        const edgeSelection = edgesGroup
            .selectAll('.edge')
            .data(links, d => `${d.source.id}-${d.target.id}`);

        edgeSelection
            .join('line')
            .attr('class', 'edge')
            .attr('x1', d => d.source.x)
            .attr('y1', d => d.source.y)
            .attr('x2', d => d.target.x)
            .attr('y2', d => d.target.y)
            .attr('stroke', d => getDomainColor(d.target.domain || 'default'))
            .attr('stroke-width', d => d.source.id === 'root' ? 3 : 1.5)
            .attr('stroke-opacity', 0.6);

        // Build JD match lookup for fast colouring
        const matchedSet = new Set();
        const missingSet = new Set();
        if (jdMatchResult) {
            (jdMatchResult.matchedSkills || []).forEach(s => matchedSet.add((s.name || '').toLowerCase()));
            (jdMatchResult.missingSkills || []).forEach(s => missingSet.add((s.name || '').toLowerCase()));
        }

        const jdFill = (d) => {
            if (d.type !== 'skill') return d.type === 'root' ? '#1e293b' : d.type === 'person' ? '#f59e0b' : getDomainColor(d.domain);
            const name = (d.name || d.label || d.id || '').toLowerCase();
            if (matchedSet.size > 0 || missingSet.size > 0) {
                if (matchedSet.has(name) || [...matchedSet].some(m => name.includes(m) || m.includes(name))) return '#10b981';
                // Skills that are in the resume but not required by JD stay dimmed
                return '#475569';
            }
            return getDomainColor(d.domain);
        };

        const jdStroke = (d) => {
            if (d.type !== 'skill') return 'white';
            const name = (d.name || d.label || d.id || '').toLowerCase();
            if (matchedSet.has(name) || [...matchedSet].some(m => name.includes(m) || m.includes(name))) return '#6ee7b7';
            return 'white';
        };

        // Render nodes
        const nodesGroup = g.select('.nodes-group');
        const nodeSelection = nodesGroup
            .selectAll('.skill-node')
            .data(displayNodes, d => d.id);

        const nodeEnter = nodeSelection
            .enter()
            .append('g')
            .attr('class', 'skill-node')
            .style('cursor', 'pointer');

        // Add circles
        nodeEnter
            .append('circle')
            .attr('r', d => d.type === 'root' ? 40 : d.type === 'domain' ? 25 : d.type === 'person' ? 20 : 15)
            .attr('fill', jdFill)
            .attr('stroke', jdStroke)
            .attr('stroke-width', d => d.type === 'person' ? 4 : 3);

        // Add labels
        nodeEnter
            .append('text')
            .attr('class', 'node-label')
            .attr('dy', d => d.type === 'skill' ? '2.5em' : '0.35em')
            .attr('text-anchor', 'middle')
            .style('fill', d => d.type === 'skill' ? '#cbd5e1' : '#ffffff')
            .style('font-weight', d => d.type === 'skill' ? '500' : 'bold')
            .style('font-size', d => d.type === 'root' ? '14px' : d.type === 'domain' ? '12px' : '10px')
            .text(d => d.name);

        // Update positions AND recolour (in case jdMatchResult changed)
        const merged = nodeSelection.merge(nodeEnter);
        merged
            .attr('transform', d => `translate(${d.x},${d.y})`);

        merged.select('circle')
            .attr('fill', jdFill)
            .attr('stroke', jdStroke);

        merged
            .attr('transform', d => `translate(${d.x},${d.y})`)
            .on('mouseenter', function (event, d) {
                d3.select(this).select('circle')
                    .transition()
                    .duration(200)
                    .attr('r', (d.type === 'root' ? 45 : d.type === 'domain' ? 30 : 20))
                    .attr('stroke-width', 4);

                showTooltip(d, event);
            })
            .on('mouseleave', function (event, d) {
                d3.select(this).select('circle')
                    .transition()
                    .duration(200)
                    .attr('r', d.type === 'root' ? 40 : d.type === 'domain' ? 25 : 15)
                    .attr('stroke-width', 3);

                hideTooltip();
            });

        // Remove old nodes
        nodeSelection.exit().remove();

    }, [displayNodes, layoutEdges, transform, showTooltip, hideTooltip, jdMatchResult]);

    return (
        <div className="tshape-canvas-container">
            <svg
                ref={svgRef}
                className="tshape-canvas"
                width={dimensions.width}
                height={dimensions.height}
            >
                <defs>
                    {/* Gradient definitions for visual effects */}
                    <linearGradient id="depth-gradient" x1="0%" y1="0%" x2="0%" y2="100%">
                        <stop offset="0%" stopColor="var(--color-primary)" stopOpacity="0.8" />
                        <stop offset="100%" stopColor="var(--color-primary)" stopOpacity="0.2" />
                    </linearGradient>
                    <linearGradient id="breadth-gradient" x1="0%" y1="0%" x2="100%" y2="0%">
                        <stop offset="0%" stopColor="var(--color-secondary)" stopOpacity="0.8" />
                        <stop offset="100%" stopColor="var(--color-secondary)" stopOpacity="0.2" />
                    </linearGradient>
                </defs>

                <g ref={gRef}>
                    <g className="hulls-group"></g>
                    <g className="labels-group"></g>
                    <g className="edges-group"></g>
                    <g className="nodes-group"></g>
                </g>
            </svg>

            <TooltipCard
                data={tooltipData}
                position={tooltipPosition}
                isVisible={tooltipVisible}
            />

            <button className="reset-zoom-btn" onClick={resetZoom}>
                Reset Zoom
            </button>
        </div>
    );
};

export default TShapeCanvas;
