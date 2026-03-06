/**
 * Color Utilities
 * Professional color palette and visual encoding for T-shape visualizations
 * 
 * Design rationale:
 * - Provides consistent color scheme across application
 * - Uses perceptually uniform color scales
 * - Ensures accessibility with sufficient contrast
 * - Supports semantic color coding for domains and metrics
 */

import * as d3 from 'd3';

/**
 * Domain color palette
 * Categorical colors for different skill domains
 */
export const DOMAIN_COLORS = {
    'Programming': '#475569',
    'Data Science': '#6366f1',
    'Machine Learning': '#8b5cf6',
    'Google-Native': '#4285f4',      // Google Blue
    'AWS-Native': '#232f3e',         // AWS Navy
    'Azure-Native': '#008ad7',       // Azure Blue
    'Open-Source': '#6d28d9',        // Purple-Violet
    'Cloud': '#0284c7',
    'Database': '#0369a1',
    'Frontend': '#0891b2',
    'Backend': '#4f46e5',
    'DevOps': '#7c3aed',
    'Management': '#4b5563',
    'Communication': '#64748b',
    'default': '#94a3b8'
};

/**
 * Get color for a domain
 * 
 * @param {string} domain - Domain name
 * @returns {string} - Hex color code
 */
export const getDomainColor = (domain) => {
    return DOMAIN_COLORS[domain] || DOMAIN_COLORS.default;
};

/**
 * Create confidence color scale
 * Maps confidence score (0-1) to color gradient
 * 
 * @returns {Function} - D3 scale function
 */
export const createConfidenceScale = () => {
    return d3.scaleSequential()
        .domain([0, 1])
        .interpolator(d3.interpolateBlues);
};

/**
 * Get color for confidence score
 * 
 * @param {number} confidence - Confidence score (0-1)
 * @returns {string} - Color
 */
export const getConfidenceColor = (confidence) => {
    const scale = createConfidenceScale();
    return scale(confidence);
};

/**
 * Get contrasting text color for background
 * Returns white or black based on background luminance
 * 
 * @param {string} bgColor - Background color (hex)
 * @returns {string} - 'white' or 'black'
 */
export const getContrastText = (bgColor) => {
    // Convert hex to RGB
    const hex = bgColor.replace('#', '');
    const r = parseInt(hex.substr(0, 2), 16);
    const g = parseInt(hex.substr(2, 2), 16);
    const b = parseInt(hex.substr(4, 2), 16);

    // Calculate relative luminance
    const luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255;

    return luminance > 0.5 ? 'black' : 'white';
};

/**
 * Create opacity scale based on edge weight
 * 
 * @param {number} minWeight - Minimum weight
 * @param {number} maxWeight - Maximum weight
 * @returns {Function} - D3 scale function
 */
export const createEdgeOpacityScale = (minWeight = 0, maxWeight = 1) => {
    return d3.scaleLinear()
        .domain([minWeight, maxWeight])
        .range([0.2, 0.8])
        .clamp(true);
};

/**
 * Get opacity for edge based on weight
 * 
 * @param {number} weight - Edge weight (similarity score)
 * @returns {number} - Opacity (0-1)
 */
export const getEdgeOpacity = (weight) => {
    const scale = createEdgeOpacityScale();
    return scale(weight || 0.5);
};

/**
 * Lighten a color by percentage
 * 
 * @param {string} color - Hex color
 * @param {number} percent - Percentage to lighten (0-100)
 * @returns {string} - Lightened hex color
 */
export const lightenColor = (color, percent) => {
    const num = parseInt(color.replace('#', ''), 16);
    const amt = Math.round(2.55 * percent);
    const R = (num >> 16) + amt;
    const G = (num >> 8 & 0x00FF) + amt;
    const B = (num & 0x0000FF) + amt;

    return '#' + (
        0x1000000 +
        (R < 255 ? R < 1 ? 0 : R : 255) * 0x10000 +
        (G < 255 ? G < 1 ? 0 : G : 255) * 0x100 +
        (B < 255 ? B < 1 ? 0 : B : 255)
    ).toString(16).slice(1);
};

/**
 * Darken a color by percentage
 * 
 * @param {string} color - Hex color
 * @param {number} percent - Percentage to darken (0-100)
 * @returns {string} - Darkened hex color
 */
export const darkenColor = (color, percent) => {
    return lightenColor(color, -percent);
};

/**
 * Get color for T-shape classification
 * 
 * @param {string} classification - T/I/Pi/Dash
 * @returns {string} - Color
 */
export const getClassificationColor = (classification) => {
    const colors = {
        'T-shaped': '#10b981',    // Green - balanced
        'I-shaped': '#3b82f6',    // Blue - specialist
        'Pi-shaped': '#8b5cf6',   // Purple - dual expertise
        'Dash-shaped': '#f59e0b', // Amber - generalist
        'Generalist': '#64748b'   // Slate - undefined
    };

    return colors[classification] || colors.Generalist;
};

/**
 * Create size scale for nodes based on confidence
 * 
 * @param {number} minConfidence - Minimum confidence
 * @param {number} maxConfidence - Maximum confidence
 * @returns {Function} - D3 scale function
 */
export const createNodeSizeScale = (minConfidence = 0, maxConfidence = 1) => {
    return d3.scaleSqrt()
        .domain([minConfidence, maxConfidence])
        .range([10, 28])
        .clamp(true);
};

/**
 * Get node radius based on confidence
 * 
 * @param {number} confidence - Confidence score (0-1)
 * @returns {number} - Radius in pixels
 */
export const getNodeRadius = (confidence) => {
    const scale = createNodeSizeScale();
    return scale(confidence || 0.5);
};
