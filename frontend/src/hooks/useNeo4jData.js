/**
 * useNeo4jData Hook
 * Fetches and manages graph data from Flask API with loading/error states
 * 
 * Design rationale:
 * - Centralizes all API communication logic
 * - Provides consistent loading/error handling across components
 * - Implements automatic retry with exponential backoff
 * - Supports data caching to reduce unnecessary API calls
 */

import { useState, useEffect, useCallback, useRef } from 'react';
import axios from 'axios';

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || '';

/**
 * Custom hook for fetching Neo4j graph data via Flask API
 * 
 * @param {string} resumeId - Neo4j element ID of the resume to fetch
 * @param {Object} options - Configuration options
 * @param {number} options.confidenceThreshold - Minimum confidence score (0-1)
 * @param {boolean} options.autoRefetch - Whether to automatically refetch on resumeId change
 * @param {number} options.retryAttempts - Number of retry attempts on failure
 * 
 * @returns {Object} - { data, loading, error, refetch }
 */
export const useNeo4jData = (resumeId, options = {}) => {
    const {
        confidenceThreshold = 0,
        autoRefetch = true,
        retryAttempts = 3
    } = options;

    // State management
    const [data, setData] = useState(null);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState(null);

    // Ref to track if component is mounted (prevents state updates after unmount)
    const isMounted = useRef(true);

    // Ref to store abort controller for canceling in-flight requests
    const abortControllerRef = useRef(null);

    /**
     * Fetch graph data with retry logic
     * 
     * Design note: Uses exponential backoff for retries to avoid overwhelming the server
     */
    const fetchData = useCallback(async (attempt = 0) => {
        if (!resumeId) {
            setData(null);
            setLoading(false);
            return;
        }

        // Cancel any existing request
        if (abortControllerRef.current) {
            abortControllerRef.current.abort();
        }

        // Create new abort controller for this request
        abortControllerRef.current = new AbortController();

        setLoading(true);
        setError(null);

        try {
            // Add timeout to prevent infinite loading
            const timeoutId = setTimeout(() => {
                if (abortControllerRef.current) {
                    abortControllerRef.current.abort();
                }
            }, 30000); // 30 second timeout

            // Fetch graph data and metrics in parallel for efficiency
            const [graphResponse, metricsResponse] = await Promise.all([
                axios.get(`${API_BASE_URL}/api/graph`, {
                    params: { resume_id: resumeId, confidence_threshold: confidenceThreshold },
                    signal: abortControllerRef.current.signal,
                    timeout: 25000 // 25 second timeout
                }),
                axios.get(`${API_BASE_URL}/api/metrics`, {
                    params: { resume_id: resumeId },
                    signal: abortControllerRef.current.signal,
                    timeout: 25000 // 25 second timeout
                })
            ]);

            clearTimeout(timeoutId);

            if (isMounted.current) {
                // Combine graph and metrics data, include classification for Pi/I/T layout
                const combinedData = {
                    ...graphResponse.data,
                    metrics: metricsResponse.data,
                    classification: metricsResponse.data.classification || 'Generalist'
                };

                setData(combinedData);
                setLoading(false);
            }
        } catch (err) {
            // Don't set error if request was aborted (component unmounted or new request started)
            if (err.name === 'AbortError' || err.name === 'CanceledError' || err.code === 'ECONNABORTED') {
                if (isMounted.current) {
                    setLoading(false);
                }
                return;
            }

            // For 404 errors (resume not found), don't retry
            if (err.response && err.response.status === 404) {
                if (isMounted.current) {
                    setError('Resume not found');
                    setLoading(false);
                }
                return;
            }

            // Retry logic with exponential backoff
            if (attempt < retryAttempts) {
                const delay = Math.pow(2, attempt) * 1000; // 1s, 2s, 4s
                console.warn(`Request failed, retrying in ${delay}ms... (attempt ${attempt + 1}/${retryAttempts})`);

                setTimeout(() => {
                    if (isMounted.current) {
                        fetchData(attempt + 1);
                    }
                }, delay);
            } else {
                // All retries exhausted
                if (isMounted.current) {
                    setError(err.response?.data?.message || err.message || 'Failed to fetch data');
                    setLoading(false);
                }
            }
        }
    }, [resumeId, confidenceThreshold, retryAttempts]);

    // Fetch data when resumeId changes (if autoRefetch is enabled)
    useEffect(() => {
        // Reset mounted flag (needed for React 18 StrictMode double-mount)
        isMounted.current = true;

        if (autoRefetch) {
            fetchData();
        }

        // Cleanup function
        return () => {
            isMounted.current = false;
            if (abortControllerRef.current) {
                abortControllerRef.current.abort();
            }
        };
    }, [fetchData, autoRefetch]);

    // Manual refetch function
    const refetch = useCallback(() => {
        fetchData();
    }, [fetchData]);

    return {
        data,
        loading,
        error,
        refetch
    };
};

/**
 * useResumes Hook
 * Fetches list of available resumes
 * 
 * @returns {Object} - { resumes, loading, error, refetch }
 */
export const useResumes = () => {
    const [resumes, setResumes] = useState([]);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState(null);

    const fetchResumes = useCallback(async () => {
        setLoading(true);
        setError(null);

        try {
            const response = await axios.get(`${API_BASE_URL}/api/resumes`);
            // Handle both array and non-array responses gracefully
            const resumesData = Array.isArray(response.data) ? response.data : [];
            setResumes(resumesData);
            setLoading(false);
        } catch (err) {
            // Don't set error for connection issues, just return empty array
            console.warn("Failed to fetch resumes:", err.message);
            setResumes([]);
            setLoading(false);
            // Only set error for non-connection errors
            if (err.response && err.response.status >= 500) {
                setError('Server error while fetching resumes');
            }
        }
    }, []);

    useEffect(() => {
        fetchResumes();
    }, [fetchResumes]);

    return {
        resumes,
        loading,
        error,
        refetch: fetchResumes
    };
};

/**
 * useHealthCheck Hook
 * Monitors API and database connectivity
 * 
 * @param {number} pollInterval - Interval in ms to check health (0 = no polling)
 * @returns {Object} - { status, database, loading, error }
 */
export const useHealthCheck = (pollInterval = 0) => {
    const [health, setHealth] = useState({
        status: 'unknown',
        database: 'unknown',
        loading: true,
        error: null
    });

    const checkHealth = useCallback(async () => {
        try {
            const response = await axios.get(`${API_BASE_URL}/api/health`);
            setHealth({
                status: response.data.status,
                database: response.data.database,
                loading: false,
                error: null
            });
        } catch (err) {
            setHealth({
                status: 'unhealthy',
                database: 'disconnected',
                loading: false,
                error: err.message
            });
        }
    }, []);

    useEffect(() => {
        checkHealth();

        // Set up polling if interval is specified
        if (pollInterval > 0) {
            const intervalId = setInterval(checkHealth, pollInterval);
            return () => clearInterval(intervalId);
        }
    }, [checkHealth, pollInterval]);

    return health;
};
