/**
 * useTooltip Hook
 * Manages tooltip visibility and intelligent positioning
 * 
 * Design rationale:
 * - Prevents tooltip from going off-screen with edge detection
 * - Debounces show/hide to prevent flickering during rapid mouse movement
 * - Provides smooth fade in/out transitions
 * - Handles portal positioning for rendering outside SVG
 */

import { useState, useCallback, useRef, useEffect } from 'react';

const TOOLTIP_OFFSET = 15; // Distance from cursor in pixels
const DEBOUNCE_DELAY = 100; // Delay before showing tooltip (ms)

/**
 * Custom hook for tooltip management
 * 
 * @param {Object} options - Configuration options
 * @returns {Object} - { tooltipData, tooltipPosition, showTooltip, hideTooltip, isVisible }
 */
export const useTooltip = (options = {}) => {
    const {
        offset = TOOLTIP_OFFSET,
        debounceDelay = DEBOUNCE_DELAY,
        edgePadding = 20 // Minimum distance from screen edges
    } = options;

    const [tooltipData, setTooltipData] = useState(null);
    const [tooltipPosition, setTooltipPosition] = useState({ x: 0, y: 0 });
    const [isVisible, setIsVisible] = useState(false);

    // Refs for debouncing
    const showTimeoutRef = useRef(null);
    const hideTimeoutRef = useRef(null);

    /**
     * Calculate intelligent tooltip position
     * Ensures tooltip stays within viewport bounds
     * 
     * @param {number} mouseX - Mouse X coordinate
     * @param {number} mouseY - Mouse Y coordinate
     * @param {Object} tooltipDimensions - { width, height } of tooltip element
     * @returns {Object} - { x, y } position for tooltip
     */
    const calculatePosition = useCallback((mouseX, mouseY, tooltipDimensions = { width: 300, height: 200 }) => {
        const viewportWidth = window.innerWidth;
        const viewportHeight = window.innerHeight;

        let x = mouseX + offset;
        let y = mouseY + offset;

        // Check right edge
        if (x + tooltipDimensions.width + edgePadding > viewportWidth) {
            x = mouseX - tooltipDimensions.width - offset;
        }

        // Check bottom edge
        if (y + tooltipDimensions.height + edgePadding > viewportHeight) {
            y = mouseY - tooltipDimensions.height - offset;
        }

        // Check left edge
        if (x < edgePadding) {
            x = edgePadding;
        }

        // Check top edge
        if (y < edgePadding) {
            y = edgePadding;
        }

        return { x, y };
    }, [offset, edgePadding]);

    /**
     * Show tooltip with data and position
     * 
     * @param {Object} data - Data to display in tooltip
     * @param {Event} event - Mouse event for positioning
     */
    const showTooltip = useCallback((data, event) => {
        // Clear any pending hide timeout
        if (hideTimeoutRef.current) {
            clearTimeout(hideTimeoutRef.current);
            hideTimeoutRef.current = null;
        }

        // Clear any pending show timeout
        if (showTimeoutRef.current) {
            clearTimeout(showTimeoutRef.current);
        }

        // Debounce show to prevent flickering
        showTimeoutRef.current = setTimeout(() => {
            const position = calculatePosition(event.clientX, event.clientY);
            setTooltipData(data);
            setTooltipPosition(position);
            setIsVisible(true);
        }, debounceDelay);
    }, [calculatePosition, debounceDelay]);

    /**
     * Hide tooltip with fade out
     */
    const hideTooltip = useCallback(() => {
        // Clear any pending show timeout
        if (showTimeoutRef.current) {
            clearTimeout(showTimeoutRef.current);
            showTimeoutRef.current = null;
        }

        // Immediate hide (CSS transition handles fade out)
        setIsVisible(false);

        // Clear data after fade out animation completes
        hideTimeoutRef.current = setTimeout(() => {
            setTooltipData(null);
        }, 300); // Match CSS transition duration
    }, []);

    /**
     * Update tooltip position on mouse move
     * Only updates if tooltip is already visible
     */
    const updatePosition = useCallback((event) => {
        if (isVisible) {
            const position = calculatePosition(event.clientX, event.clientY);
            setTooltipPosition(position);
        }
    }, [isVisible, calculatePosition]);

    // Cleanup timeouts on unmount
    useEffect(() => {
        return () => {
            if (showTimeoutRef.current) {
                clearTimeout(showTimeoutRef.current);
            }
            if (hideTimeoutRef.current) {
                clearTimeout(hideTimeoutRef.current);
            }
        };
    }, []);

    return {
        tooltipData,
        tooltipPosition,
        isVisible,
        showTooltip,
        hideTooltip,
        updatePosition
    };
};
