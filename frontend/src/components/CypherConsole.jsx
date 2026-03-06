import React, { useState } from 'react';
import axios from 'axios';
import './CypherConsole.css';

const CypherConsole = ({ onResultsApplied }) => {
    const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || '';
    const [query, setQuery] = useState('MATCH (n) RETURN n LIMIT 10');
    const [results, setResults] = useState(null);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState(null);

    const executeQuery = async () => {
        setLoading(true);
        setError(null);
        try {
            const response = await axios.post('/api/query', { query });
            setResults(response.data);
        } catch (err) {
            setError(err.response?.data?.message || err.message || "Query execution failed");
        } finally {
            setLoading(false);
        }
    };

    const applyToGraph = () => {
        if (!results) return;

        // Transform complex Neo4j results for the graph if possible
        // For now, we manually notify the user or try to parse nodes/edges
        alert("Query results retrieved! In a production environment, these would be injected into the visualization.");
        if (onResultsApplied) {
            onResultsApplied(results);
        }
    };

    return (
        <div className="cypher-console">
            <div className="console-header">
                <h3>Cypher Query Console</h3>
                <button className="close-btn" onClick={() => setResults(null)}>Clear</button>
            </div>

            <div className="query-box">
                <div className="sample-queries">
                    <span className="sample-label">Samples:</span>
                    <button onClick={() => setQuery("MATCH (s:Skill) RETURN s.name, s.confidence_score ORDER BY s.confidence_score DESC LIMIT 5")}>Top Skills</button>
                    <button onClick={() => setQuery("MATCH (r:Resume)-[:HAS_SKILL]->(s:Skill) RETURN r.candidate_name, count(s) as skill_count")}>Resume Coverage</button>
                    <button onClick={() => setQuery("MATCH (s1:Skill)-[r:SIMILAR]-(s2:Skill) RETURN s1.name, s2.name, r.weight LIMIT 10")}>Similarity</button>
                </div>
                <textarea
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                    placeholder="Enter Cypher query..."
                    rows={4}
                />
                <button
                    className="execute-btn"
                    onClick={executeQuery}
                    disabled={loading}
                >
                    {loading ? "Running..." : "▶ Run Query"}
                </button>
            </div>

            {error && <div className="console-error">{error}</div>}

            {results && (
                <div className="results-container">
                    <div className="results-info">
                        <span>Retrieved {results.length} rows</span>
                        <button className="apply-btn" onClick={applyToGraph}>Apply to Graph</button>
                    </div>
                    <div className="results-table-wrapper">
                        <table className="results-table">
                            <thead>
                                <tr>
                                    {results.length > 0 && Object.keys(results[0]).map(key => (
                                        <th key={key}>{key}</th>
                                    ))}
                                </tr>
                            </thead>
                            <tbody>
                                {results.map((row, i) => (
                                    <tr key={i}>
                                        {Object.values(row).map((val, j) => (
                                            <td key={j}>{typeof val === 'object' ? JSON.stringify(val) : String(val)}</td>
                                        ))}
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                </div>
            )}
        </div>
    );
};

export default CypherConsole;
