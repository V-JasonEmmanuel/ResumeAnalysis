/**
 * Graph Transformation Utilities
 * Data processing functions for graph visualization
 * 
 * Design rationale:
 * - Provides reusable transformations for graph data
 * - Handles domain clustering and convex hull calculations
 * - Implements graph metrics (centrality, clustering)
 * - Supports filtering and normalization
 */

import * as d3 from 'd3';
import { Delaunay } from 'd3-delaunay';

/**
 * Calculate convex hull for a set of points
 * Uses d3-delaunay for efficient computation
 * 
 * @param {Array} points - Array of {x, y} points
 * @returns {Array} - Array of hull points in order
 */
export const calculateConvexHull = (points) => {
    if (points.length < 3) {
        return points;
    }

    try {
        const delaunay = Delaunay.from(points.map(p => [p.x, p.y]));
        const hull = delaunay.hull;

        // Convert hull indices to points
        return Array.from(hull).map(i => points[i]);
    } catch (error) {
        console.warn('Convex hull calculation failed:', error);
        return points;
    }
};

/**
 * Group nodes by domain
 * 
 * @param {Array} nodes - Array of skill nodes
 * @returns {Object} - Map of domain -> nodes
 */
export const clusterByDomain = (nodes) => {
    const clusters = {};

    nodes.forEach(node => {
        const domain = node.domain || 'Unknown';
        if (!clusters[domain]) {
            clusters[domain] = [];
        }
        clusters[domain].push(node);
    });

    return clusters;
};

/**
 * Calculate domain convex hulls
 * 
 * @param {Array} nodes - Array of nodes with x, y, domain properties
 * @param {number} padding - Padding around hull in pixels
 * @returns {Array} - Array of {domain, hull} objects
 */
export const calculateDomainHulls = (nodes, padding = 30) => {
    const clusters = clusterByDomain(nodes);
    const hulls = [];

    Object.entries(clusters).forEach(([domain, domainNodes]) => {
        if (domainNodes.length < 3) {
            // Not enough points for hull, skip
            return;
        }

        const hull = calculateConvexHull(domainNodes);
        const expandedHull = expandPolygon(hull, padding);

        hulls.push({
            domain,
            hull: expandedHull,
            nodeCount: domainNodes.length
        });
    });

    return hulls;
};

/**
 * Expand polygon outward by padding amount
 * 
 * @param {Array} points - Polygon points
 * @param {number} padding - Padding in pixels
 * @returns {Array} - Expanded polygon points
 */
export const expandPolygon = (points, padding) => {
    if (points.length < 3) {
        return points;
    }

    // Calculate centroid
    const centroid = polygonCentroid(points);

    // Expand each point away from centroid
    return points.map(point => {
        const dx = point.x - centroid.x;
        const dy = point.y - centroid.y;
        const distance = Math.sqrt(dx * dx + dy * dy);

        if (distance === 0) {
            return point;
        }

        const ratio = (distance + padding) / distance;

        return {
            x: centroid.x + dx * ratio,
            y: centroid.y + dy * ratio
        };
    });
};

/**
 * Calculate polygon centroid
 * 
 * @param {Array} points - Polygon points
 * @returns {Object} - {x, y} centroid
 */
export const polygonCentroid = (points) => {
    if (points.length === 0) {
        return { x: 0, y: 0 };
    }

    const sum = points.reduce((acc, point) => ({
        x: acc.x + point.x,
        y: acc.y + point.y
    }), { x: 0, y: 0 });

    return {
        x: sum.x / points.length,
        y: sum.y / points.length
    };
};

/**
 * Filter nodes by confidence threshold
 * 
 * @param {Array} nodes - Array of nodes
 * @param {number} threshold - Minimum confidence (0-1)
 * @returns {Array} - Filtered nodes
 */
export const filterByConfidence = (nodes, threshold) => {
    return nodes.filter(node => (node.confidence || 0) >= threshold);
};

/**
 * Normalize node positions to fit within bounds
 * 
 * @param {Array} nodes - Array of nodes with x, y
 * @param {Object} bounds - {width, height, padding}
 * @returns {Array} - Nodes with normalized positions
 */
export const normalizePositions = (nodes, bounds) => {
    if (nodes.length === 0) {
        return nodes;
    }

    const { width, height, padding = 50 } = bounds;

    // Find current bounds
    const xExtent = d3.extent(nodes, d => d.x);
    const yExtent = d3.extent(nodes, d => d.y);

    const currentWidth = xExtent[1] - xExtent[0];
    const currentHeight = yExtent[1] - yExtent[0];

    // Calculate scale to fit within bounds
    const scaleX = (width - 2 * padding) / currentWidth;
    const scaleY = (height - 2 * padding) / currentHeight;
    const scale = Math.min(scaleX, scaleY);

    // Normalize positions
    return nodes.map(node => ({
        ...node,
        x: padding + (node.x - xExtent[0]) * scale,
        y: padding + (node.y - yExtent[0]) * scale
    }));
};

/**
 * Calculate betweenness centrality for nodes
 * Simplified implementation for visualization purposes
 * 
 * @param {Array} nodes - Array of nodes
 * @param {Array} edges - Array of edges
 * @returns {Object} - Map of node id -> centrality score
 */
export const calculateCentrality = (nodes, edges) => {
    const centrality = {};

    // Initialize all nodes with 0 centrality
    nodes.forEach(node => {
        centrality[node.id] = 0;
    });

    // Simple degree centrality (number of connections)
    edges.forEach(edge => {
        centrality[edge.source] = (centrality[edge.source] || 0) + 1;
        centrality[edge.target] = (centrality[edge.target] || 0) + 1;
    });

    // Normalize by max degree
    const maxDegree = Math.max(...Object.values(centrality), 1);
    Object.keys(centrality).forEach(id => {
        centrality[id] /= maxDegree;
    });

    return centrality;
};

/**
 * Find connected components in graph
 * 
 * @param {Array} nodes - Array of nodes
 * @param {Array} edges - Array of edges
 * @returns {Array} - Array of component arrays
 */
export const findConnectedComponents = (nodes, edges) => {
    const visited = new Set();
    const components = [];

    // Build adjacency list
    const adjacency = {};
    nodes.forEach(node => {
        adjacency[node.id] = [];
    });
    edges.forEach(edge => {
        adjacency[edge.source].push(edge.target);
        adjacency[edge.target].push(edge.source);
    });

    // DFS to find components
    const dfs = (nodeId, component) => {
        visited.add(nodeId);
        component.push(nodeId);

        adjacency[nodeId].forEach(neighborId => {
            if (!visited.has(neighborId)) {
                dfs(neighborId, component);
            }
        });
    };

    nodes.forEach(node => {
        if (!visited.has(node.id)) {
            const component = [];
            dfs(node.id, component);
            components.push(component);
        }
    });

    return components;
};

/**
 * Calculate bounding boxes for domains
 * 
 * @param {Array} nodes - Array of nodes with x, y, domain properties
 * @param {number} padding - Padding around box in pixels
 * @returns {Array} - Array of {domain, box} objects
 */
export const calculateDomainBoxes = (nodes, padding = 40) => {
    const clusters = clusterByDomain(nodes);
    const boxes = [];

    Object.entries(clusters).forEach(([domain, domainNodes]) => {
        if (domainNodes.length === 0) return;

        const xExtent = d3.extent(domainNodes, d => d.x);
        const yExtent = d3.extent(domainNodes, d => d.y);

        boxes.push({
            domain,
            x: xExtent[0] - padding,
            y: yExtent[0] - padding,
            width: Math.max((xExtent[1] - xExtent[0]) + 2 * padding, 350), // Min size for headers
            height: Math.max((yExtent[1] - yExtent[0]) + 2 * padding, 200),
            nodeCount: domainNodes.length
        });
    });

    return boxes;
};

/**
 * Build a hierarchical structure for D3 tree layouts with Pi/I/T-specific layouts
 * 
 * @param {Object} data - {nodes, edges, classification}
 * @param {string} rootName - Name for the root node
 * @param {string} classification - 'T-shaped', 'I-shaped', 'Pi-shaped', or 'Generalist'
 * @returns {Object} - Hierarchical data structure
 */
export const buildSkillHierarchy = (data, rootName = "AI Profile", classification = 'Generalist') => {
    if (!data || !data.nodes) return null;

    const clusters = clusterByDomain(data.nodes);
    const root = {
        name: rootName,
        id: 'root',
        type: 'root',
        classification,
        children: []
    };

    // Different layouts based on classification
    if (classification === 'Pi-shaped') {
        // Pi: Two deep domains as primary branches
        const sortedDomains = Object.entries(clusters)
            .map(([domain, nodes]) => ({
                domain,
                nodes,
                avgConfidence: nodes.reduce((sum, n) => sum + (n.confidence || 0), 0) / nodes.length
            }))
            .sort((a, b) => b.avgConfidence - a.avgConfidence);

        const primaryDomains = sortedDomains.slice(0, 2);
        const otherDomains = sortedDomains.slice(2);

        primaryDomains.forEach(({ domain, nodes }) => {
            const domainNode = {
                name: domain,
                id: `domain-${domain}`,
                type: 'domain',
                domain,
                primary: true,
                children: nodes.map(node => ({
                    ...node,
                    name: node.label || node.id,
                    type: 'skill'
                }))
            };
            root.children.push(domainNode);
        });

        if (otherDomains.length > 0) {
            const othersNode = {
                name: 'Other Skills',
                id: 'domain-others',
                type: 'domain',
                domain: 'Others',
                primary: false,
                children: otherDomains.flatMap(({ domain, nodes }) =>
                    nodes.map(node => ({
                        ...node,
                        name: node.label || node.id,
                        type: 'skill',
                        domain
                    }))
                )
            };
            root.children.push(othersNode);
        }
    } else if (classification === 'I-shaped') {
        // I: One deep domain as central pillar
        const sortedDomains = Object.entries(clusters)
            .map(([domain, nodes]) => ({
                domain,
                nodes,
                avgConfidence: nodes.reduce((sum, n) => sum + (n.confidence || 0), 0) / nodes.length
            }))
            .sort((a, b) => b.avgConfidence - a.avgConfidence);

        const primaryDomain = sortedDomains[0];
        const otherDomains = sortedDomains.slice(1);

        if (primaryDomain) {
            const domainNode = {
                name: primaryDomain.domain,
                id: `domain-${primaryDomain.domain}`,
                type: 'domain',
                domain: primaryDomain.domain,
                primary: true,
                children: primaryDomain.nodes.map(node => ({
                    ...node,
                    name: node.label || node.id,
                    type: 'skill'
                }))
            };
            root.children.push(domainNode);
        }

        if (otherDomains.length > 0) {
            const othersNode = {
                name: 'Supporting Skills',
                id: 'domain-supporting',
                type: 'domain',
                domain: 'Supporting',
                primary: false,
                children: otherDomains.flatMap(({ domain, nodes }) =>
                    nodes.map(node => ({
                        ...node,
                        name: node.label || node.id,
                        type: 'skill',
                        domain
                    }))
                )
            };
            root.children.push(othersNode);
        }
    } else {
        // T-shaped or Generalist: Standard domain clustering
        Object.entries(clusters).forEach(([domain, nodes]) => {
            const domainNode = {
                name: domain,
                id: `domain-${domain}`,
                type: 'domain',
                domain,
                primary: classification === 'T-shaped',
                children: nodes.map(node => ({
                    ...node,
                    name: node.label || node.id,
                    type: 'skill'
                }))
            };
            root.children.push(domainNode);
        });
    }

    return root;
};
