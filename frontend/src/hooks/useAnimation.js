/**
 * useAnimation Hook
 * Orchestrates T-shape animation sequences with state management
 * 
 * Design rationale:
 * - Provides state machine for animation lifecycle
 * - Supports multiple animation types (depth, breadth, comparison)
 * - Handles easing and duration management
 * - Allows cancellation and callbacks
 */

import { useState, useCallback, useRef, useEffect } from 'react';

/**
 * Animation states
 */
export const ANIMATION_STATE = {
    IDLE: 'idle',
    RUNNING: 'running',
    COMPLETE: 'complete',
    CANCELLED: 'cancelled'
};

/**
 * Animation types
 */
export const ANIMATION_TYPE = {
    DEPTH: 'depth',
    BREADTH: 'breadth',
    COMPARISON: 'comparison',
    RESET: 'reset'
};

/**
 * Custom hook for animation orchestration
 * 
 * @param {Object} options - Configuration options
 * @returns {Object} - Animation state and control functions
 */
export const useAnimation = (options = {}) => {
    const {
        defaultDuration = 3000,
        defaultEasing = 'cubic-bezier(0.4, 0.0, 0.2, 1)', // Material Design standard easing
        onStart = null,
        onComplete = null,
        onCancel = null
    } = options;

    const [animationState, setAnimationState] = useState(ANIMATION_STATE.IDLE);
    const [animationType, setAnimationType] = useState(null);
    const [animationPayload, setAnimationPayload] = useState(null);
    const [progress, setProgress] = useState(0);
    const [duration, setDuration] = useState(defaultDuration);

    // Refs for animation frame and timing
    const animationFrameRef = useRef(null);
    const startTimeRef = useRef(null);

    /**
     * Easing functions
     * Converts linear progress (0-1) to eased progress
     */
    const easingFunctions = {
        linear: (t) => t,
        easeInOut: (t) => t < 0.5 ? 2 * t * t : -1 + (4 - 2 * t) * t,
        easeOut: (t) => t * (2 - t),
        easeIn: (t) => t * t,
        // Custom cubic bezier approximation
        cubicBezier: (t) => {
            // Approximation of cubic-bezier(0.4, 0.0, 0.2, 1)
            return t * t * (3 - 2 * t);
        }
    };

    /**
     * Animation loop using requestAnimationFrame
     * Provides smooth 60fps animations
     */
    const animate = useCallback((timestamp) => {
        if (!startTimeRef.current) {
            startTimeRef.current = timestamp;
        }

        const elapsed = timestamp - startTimeRef.current;
        const linearProgress = Math.min(elapsed / duration, 1);

        // Apply easing
        const easedProgress = easingFunctions.cubicBezier(linearProgress);
        setProgress(easedProgress);

        if (linearProgress < 1) {
            // Continue animation
            animationFrameRef.current = requestAnimationFrame(animate);
        } else {
            // Animation complete
            setAnimationState(ANIMATION_STATE.COMPLETE);
            if (onComplete) {
                onComplete(animationType);
            }
        }
    }, [duration, animationType, onComplete]);

    /**
     * @param {string} type - Animation type (depth, breadth, comparison, reset)
     * @param {number} customDuration - Optional custom duration in ms
     * @param {any} payload - Optional payload for the animation (e.g. shape type)
     */
    const startAnimation = useCallback((type, customDuration = null, payload = null) => {
        // Cancel any running animation
        if (animationFrameRef.current) {
            cancelAnimationFrame(animationFrameRef.current);
        }

        // Reset state
        startTimeRef.current = null;
        setProgress(0);
        setAnimationType(type);
        setAnimationPayload(payload);
        setDuration(customDuration || defaultDuration);
        setAnimationState(ANIMATION_STATE.RUNNING);

        // Call onStart callback
        if (onStart) {
            onStart(type);
        }

        // Start animation loop
        animationFrameRef.current = requestAnimationFrame(animate);
    }, [defaultDuration, animate, onStart]);

    /**
     * Cancel running animation
     */
    const cancelAnimation = useCallback(() => {
        if (animationFrameRef.current) {
            cancelAnimationFrame(animationFrameRef.current);
            animationFrameRef.current = null;
        }

        setAnimationState(ANIMATION_STATE.CANCELLED);
        setProgress(0);

        if (onCancel) {
            onCancel(animationType);
        }
    }, [animationType, onCancel]);

    /**
     * Reset animation to idle state
     */
    const resetAnimation = useCallback(() => {
        if (animationFrameRef.current) {
            cancelAnimationFrame(animationFrameRef.current);
            animationFrameRef.current = null;
        }

        startTimeRef.current = null;
        setAnimationState(ANIMATION_STATE.IDLE);
        setAnimationType(null);
        setAnimationPayload(null);
        setProgress(0);
    }, []);

    // Cleanup on unmount
    useEffect(() => {
        return () => {
            if (animationFrameRef.current) {
                cancelAnimationFrame(animationFrameRef.current);
            }
        };
    }, []);

    return {
        animationState,
        animationType,
        animationPayload,
        progress,
        duration,
        startAnimation,
        cancelAnimation,
        resetAnimation,
        isRunning: animationState === ANIMATION_STATE.RUNNING,
        isComplete: animationState === ANIMATION_STATE.COMPLETE,
        isIdle: animationState === ANIMATION_STATE.IDLE
    };
};
