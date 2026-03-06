/**
 * useGraphLayout Hook
 * Manages D3 force simulation for graph layout
 * 
 * Design rationale:
 * - Encapsulates all D3 force simulation logic
 * - Provides domain-based clustering through custom forces
 * - Handles simulation lifecycle (start/stop/restart)
 * - Updates component state on each simulation tick for smooth animations
 */

import { useState, useEffect, useRef, useCallback } from 'react';
import * as d3 from 'd3';

/**
 * Custom hook for D3 force-directed graph layout
 * 
 * @param {Array} nodes - Array of node objects with id, domain, etc.
 * @param {Array} edges - Array of edge objects with source, target, weight
 * @param {Object} dimensions - { width, height } of the SVG canvas
 * @param {Object} options - Configuration options for forces
 * 
 * @returns {Object} - { layoutNodes, layoutEdges, simulation, restart }
 */
export const useGraphLayout = (nodes, edges, dimensions, options = {}) => {
    const {
        linkDistance = 100,
        linkStrength = 0.5,
        chargeStrength = -300,
        collideRadius = 30,
        centerStrength = 0.1,
        domainClusterStrength = 0.3
    } = options;

    // State for layout positions (updated on each tick)
    const [layoutNodes, setLayoutNodes] = useState([]);
    const [layoutEdges, setLayoutEdges] = useState([]);

    // Ref to store the simulation instance
    const simulationRef = useRef(null);

    /**
     * Initialize or update the force simulation
     * 
     * Design note: We create a new simulation when nodes/edges change,
     * but reuse the same simulation for dimension changes to maintain stability
     */
    useEffect(() => {
        if (!nodes || nodes.length === 0 || !dimensions.width || !dimensions.height) {
            return;
        }

        // Create deep copies to avoid mutating original data
        const nodesCopy = nodes.map(node => ({ ...node }));
        const edgesCopy = edges.map(edge => ({ ...edge }));

        // Create or update simulation
        if (!simulationRef.current) {
            simulationRef.current = d3.forceSimulation(nodesCopy);
        } else {
            simulationRef.current.nodes(nodesCopy);
        }

        const simulation = simulationRef.current;

        // Create domain centers in a compact circular layout
        const domainCenters = getDomainCenters(nodesCopy, dimensions);

        // Configure forces
        simulation
            // Link force: pulls connected nodes together
            .force('link', d3.forceLink(edgesCopy)
                .id(d => d.id)
                .distance(100) // Tighter grouping inside containers
                .strength(d => {
                    const isCrossDomain = d.source.domain !== d.target.domain;
                    return isCrossDomain ? 0.01 : 0.4;
                })
            )
            // Charge force: pushes all nodes apart
            .force('charge', d3.forceManyBody()
                .strength(-2000)
            )
            // Strict X/Y forces pull nodes to their domain centers
            .force('x', d3.forceX()
                .x(d => domainCenters[d.domain || 'default']?.x || dimensions.width / 2)
                .strength(0.5)
            )
            .force('y', d3.forceY()
                .y(d => domainCenters[d.domain || 'default']?.y || dimensions.height / 2)
                .strength(0.5)
            )
            // Center force: keeps the whole mess in the middle
            .force('center', d3.forceCenter(dimensions.width / 2, dimensions.height / 2)
                .strength(0.1)
            )
            // Collision force: prevents node overlap
            .force('collide', d3.forceCollide()
                .radius(85)
                .strength(1)
            );

        // Update state on each simulation tick
        // Design note: We throttle updates to ~60fps for performance
        let lastUpdate = 0;
        const throttleMs = 16; // ~60fps

        simulation.on('tick', () => {
            const now = Date.now();
            if (now - lastUpdate < throttleMs) {
                return;
            }
            lastUpdate = now;

            setLayoutNodes([...nodesCopy]);
            setLayoutEdges([...edgesCopy]);
        });

        // Restart simulation with higher alpha and slower decay for more robust movement
        simulation.alpha(1).alphaDecay(0.01).restart();

        // Cleanup
        return () => {
            if (simulation) {
                simulation.stop();
            }
        };
    }, [nodes, edges, dimensions, linkDistance, linkStrength, chargeStrength,
        collideRadius, centerStrength, domainClusterStrength]);

    /**
     * Manually restart the simulation
     * Useful for triggering layout recalculation after user interactions
     */
    const restart = useCallback((alpha = 0.3) => {
        if (simulationRef.current) {
            simulationRef.current.alpha(alpha).restart();
        }
    }, []);

    /**
     * Stop the simulation
     * Useful for freezing the layout during animations
     */
    const stop = useCallback(() => {
        if (simulationRef.current) {
            simulationRef.current.stop();
        }
    }, []);

    return {
        layoutNodes,
        layoutEdges,
        simulation: simulationRef.current,
        restart,
        stop
    };
};

/**
 * Calculate centers for each domain in a compact circular layout
 */
function getDomainCenters(nodes, dimensions) {
    const domains = [...new Set(nodes.map(n => n.domain || 'default'))];
    const centers = {};

    const centerX = dimensions.width / 2;
    const centerY = dimensions.height / 2;
    const radius = Math.min(dimensions.width, dimensions.height) * 0.3; // Smaller radius for compactness

    domains.forEach((domain, i) => {
        const angle = (i / domains.length) * 2 * Math.PI - Math.PI / 2;
        centers[domain] = {
            x: centerX + radius * Math.cos(angle),
            y: centerY + radius * Math.sin(angle)
        };
    });

    return centers;
}

/**
 * useZoom Hook
 * Manages D3 zoom behavior for SVG canvas
 * 
 * @param {Object} svgRef - React ref to the SVG element
 * @param {Object} options - Zoom configuration
 * @returns {Object} - { transform, resetZoom }
 */
export const useZoom = (svgRef, options = {}) => {
    const {
        scaleExtent = [0.1, 4],
        translateExtent = null
    } = options;

    const [transform, setTransform] = useState(d3.zoomIdentity);
    const zoomBehaviorRef = useRef(null);

    useEffect(() => {
        if (!svgRef.current) {
            return;
        }

        const svg = d3.select(svgRef.current);

        // Create zoom behavior
        const zoom = d3.zoom()
            .scaleExtent(scaleExtent)
            .on('zoom', (event) => {
                setTransform(event.transform);
            });

        if (translateExtent) {
            zoom.translateExtent(translateExtent);
        }

        // Apply zoom to SVG
        svg.call(zoom);
        zoomBehaviorRef.current = zoom;

        // Cleanup
        return () => {
            svg.on('.zoom', null);
        };
    }, [svgRef, scaleExtent, translateExtent]);

    const resetZoom = useCallback(() => {
        if (svgRef.current && zoomBehaviorRef.current) {
            d3.select(svgRef.current)
                .transition()
                .duration(750)
                .call(zoomBehaviorRef.current.transform, d3.zoomIdentity);
        }
    }, [svgRef]);

    return {
        transform,
        resetZoom
    };
};
