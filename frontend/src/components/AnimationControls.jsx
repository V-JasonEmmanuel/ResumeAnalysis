/**
 * AnimationControls Component
 * Control panel for triggering T-shape animations
 */

import React, { useState } from 'react';
import { ANIMATION_TYPE } from '../hooks/useAnimation';
import './AnimationControls.css';

const AnimationControls = ({ onAnimationStart, isAnimating }) => {
    const [duration, setDuration] = useState(3000);

    const handleDepthClick = () => {
        onAnimationStart(ANIMATION_TYPE.DEPTH, duration);
    };

    const handleBreadthClick = () => {
        onAnimationStart(ANIMATION_TYPE.BREADTH, duration);
    };


    const handleResetClick = () => {
        onAnimationStart(ANIMATION_TYPE.RESET, duration);
    };

    return (
        <div className="animation-controls">
            <h3 className="controls-title">Skill Profile Analysis</h3>

            <div className="controls-section">
                <label className="control-label">
                    Duration: {(duration / 1000).toFixed(1)}s
                </label>
                <input
                    type="range"
                    min="2000"
                    max="5000"
                    step="500"
                    value={duration}
                    onChange={(e) => setDuration(Number(e.target.value))}
                    className="duration-slider"
                    disabled={isAnimating}
                />
            </div>

            <div className="controls-section">
                <div className="button-group">
                    <button
                        className="animation-btn depth-btn"
                        onClick={handleDepthClick}
                        disabled={isAnimating}
                    >
                        <span className="btn-icon">↓</span>
                        Show Depth
                    </button>

                    <button
                        className="animation-btn breadth-btn"
                        onClick={handleBreadthClick}
                        disabled={isAnimating}
                    >
                        <span className="btn-icon">↔</span>
                        Show Breadth
                    </button>
                </div>
            </div>

            <div className="controls-section">
                <button
                    className="animation-btn reset-btn"
                    onClick={handleResetClick}
                    disabled={isAnimating}
                >
                    <span className="btn-icon">↺</span>
                    Reset Layout
                </button>
            </div>

            {isAnimating && (
                <div className="animation-indicator">
                    <div className="indicator-spinner"></div>
                    <span>Animation in progress...</span>
                </div>
            )}
        </div>
    );
};

export default AnimationControls;
