/**
 * LoadingState Component
 * Professional loading spinner with status message
 */

import React from 'react';
import './LoadingState.css';

const LoadingState = ({ message = 'Loading graph data...' }) => {
    return (
        <div className="loading-state">
            <div className="loading-spinner">
                <div className="spinner-ring"></div>
                <div className="spinner-ring"></div>
                <div className="spinner-ring"></div>
            </div>
            <p className="loading-message">{message}</p>
        </div>
    );
};

export default LoadingState;
