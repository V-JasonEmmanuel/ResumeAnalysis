/**
 * ResumeSelector Component
 * Dropdown to select which resume's T-shape to visualize
 */

import React from 'react';
import { useResumes } from '../hooks/useNeo4jData';
import './ResumeSelector.css';

const ResumeSelector = ({ selectedResumeId, onResumeChange }) => {
    const { resumes, loading, error } = useResumes();

    if (loading) {
        return (
            <div className="resume-selector">
                <label className="selector-label">Resume:</label>
                <div className="selector-loading">Loading resumes...</div>
            </div>
        );
    }

    if (error) {
        return (
            <div className="resume-selector">
                <label className="selector-label">Resume:</label>
                <div className="selector-error">Failed to load resumes</div>
            </div>
        );
    }

    return (
        <div className="resume-selector">
            <label className="selector-label" htmlFor="resume-select">
                Resume:
            </label>
            <select
                id="resume-select"
                className="resume-dropdown"
                value={selectedResumeId || ''}
                onChange={(e) => onResumeChange(e.target.value)}
            >
                <option value="" disabled>
                    Select a resume
                </option>
                {resumes.map((resume) => (
                    <option key={resume.id} value={resume.id}>
                        {resume.candidateName || resume.name}
                        {resume.uploadDate && ` (${new Date(resume.uploadDate).toLocaleDateString()})`}
                    </option>
                ))}
            </select>
        </div>
    );
};

export default ResumeSelector;
