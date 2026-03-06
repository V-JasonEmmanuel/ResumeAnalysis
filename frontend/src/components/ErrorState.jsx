/**
 * ErrorState Component
 * Error display with retry button and helpful messages
 */

import React from 'react';
import './ErrorState.css';

const ErrorState = ({ error, onRetry }) => {
    return (
        <div className="error-state">
            <div className="error-icon">⚠️</div>
            <h2 className="error-title">Something went wrong</h2>
            <p className="error-message">{error || 'An unexpected error occurred'}</p>

            {onRetry && (
                <button className="error-retry-btn" onClick={onRetry}>
                    Try Again
                </button>
            )}

            <div className="error-help">
                <p className="error-help-title">Troubleshooting tips:</p>
                <ul className="error-help-list">
                    <li>Check that the Flask API is running on port 5000</li>
                    <li>Verify Neo4j database is accessible</li>
                    <li>Ensure the resume exists in the database</li>
                    <li>Check browser console for detailed error messages</li>
                </ul>
            </div>
        </div>
    );
};

export default ErrorState;
