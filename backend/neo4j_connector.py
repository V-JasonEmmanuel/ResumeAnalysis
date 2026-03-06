"""
Neo4j Database Connector
Handles connection pooling, session management, and query execution for the T-Shape skill graph.
"""

from neo4j import GraphDatabase
from typing import List, Dict, Any, Optional
import logging
import os
import uuid

# Configure logging for database operations
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class Neo4jConnector:
    """
    Manages Neo4j database connections and provides query execution utilities.
    
    Design rationale:
    - Uses connection pooling for efficient resource management
    - Implements context managers for automatic session cleanup
    - Provides typed query methods for common graph operations
    - Handles errors gracefully with detailed logging
    """
    
    def __init__(self, uri: str, user: str, password: str):
        """
        Initialize Neo4j driver with connection pooling.
        
        Args:
            uri: Neo4j bolt URI (e.g., bolt://localhost:7687)
            user: Database username
            password: Database password
        """
        self.driver = None
        self.connected = False
        try:
            self.driver = GraphDatabase.driver(uri, auth=(user, password))
            # Verify connectivity on initialization
            self.driver.verify_connectivity()
            self.connected = True
            logger.info(f"Successfully connected to Neo4j at {uri}")
        except Exception as e:
            logger.warning(f"Failed to connect to Neo4j: {str(e)}. Running in offline mode.")
            self.connected = False
            # Don't raise - allow app to run without Neo4j
    
    def close(self):
        """Close the driver connection pool."""
        if self.driver:
            self.driver.close()
            logger.info("Neo4j connection closed")
    
    def execute_query(
        self,
        query: str,
        parameters: Optional[Dict[str, Any]] = None,
        **kwargs: Any,
    ) -> List[Dict[str, Any]]:
        """
        Execute a Cypher query and return results as a list of dictionaries.
        
        Args:
            query: Cypher query string
            parameters: Optional query parameters for parameterized queries
            
        Returns:
            List of result records as dictionaries
            
        Design note: Uses session.run() for simple queries. For complex transactions,
        use execute_write() or execute_read() methods instead.
        """
        if not self.connected or not self.driver:
            logger.warning("Neo4j not connected, returning empty result")
            return []
            
        parameters = parameters or {}
        if kwargs:
            parameters = {**parameters, **kwargs}
        
        try:
            with self.driver.session() as session:
                result = session.run(query, parameters)
                # Convert Result object to list of dictionaries
                records = [dict(record) for record in result]
                logger.info(f"Query executed successfully, returned {len(records)} records")
                return records
        except Exception as e:
            logger.error(f"Query execution failed: {str(e)}\nQuery: {query}")
            # Return empty list instead of raising to allow app to continue
            return []
    
    def get_all_resumes(self) -> List[Dict[str, Any]]:
        """
        Retrieve all resume nodes from the database.
        
        Returns:
            List of resume dictionaries with id, name, and metadata
        """
        query = """
        MATCH (r:Resume)
        RETURN 
            elementId(r) as id,
            r.filename as name,
            toString(r.upload_date) as uploadDate,
            r.candidate_name as candidateName
        ORDER BY r.upload_date DESC
        """
        return self.execute_query(query)
    
    def get_resume_graph(self, resume_id: str) -> Dict[str, Any]:
        """
        Retrieve complete T-shape graph for a specific resume.
        
        Args:
            resume_id: Neo4j element ID of the resume node
            
        Returns:
            Dictionary containing nodes, edges, and domain information
        """
        # Step 1: Get all skills for this resume
        skill_query = """
        MATCH (r:Resume) WHERE elementId(r) = $resume_id
        MATCH (r)-[:HAS_SKILL]->(s:Skill)
        RETURN 
            elementId(s) as id,
            s.name as label,
            'skill' as type,
            s.domain as domain,
            s.confidence_score as confidence,
            s.detection_method as detectionMethod,
            s.evidence_text as evidence,
            s.betweenness_centrality as centrality,
            s.clustering_coefficient as clustering,
            s.pagerank_score as pageRank,
            s.role_relevance_score as roleRelevance
        """
        nodes = self.execute_query(skill_query, {"resume_id": resume_id})
        
        if not nodes:
            logger.warning(f"No skills found for resume {resume_id}")
            return {"nodes": [], "edges": [], "domains": []}
            
        node_ids = [node['id'] for node in nodes]
        
        # Step 2: Get all semantic similarities between these skills
        edge_query = """
        MATCH (s1:Skill)-[sim:SIMILAR_TO]->(s2:Skill)
        WHERE elementId(s1) IN $node_ids AND elementId(s2) IN $node_ids
        RETURN 
            elementId(s1) as source,
            elementId(s2) as target,
            sim.similarity_score as weight,
            'semantic_similarity' as type
        """
        edges = self.execute_query(edge_query, {"node_ids": node_ids})
        
        # Step 3: Calculate domain statistics
        domains_query = """
        MATCH (r:Resume) WHERE elementId(r) = $resume_id
        MATCH (r)-[:HAS_SKILL]->(s:Skill)
        WITH s.domain as domain, count(s) as skillCount, avg(s.confidence_score) as avgConf
        RETURN 
            domain as name,
            skillCount,
            avgConf as avgConfidence
        """
        domains = self.execute_query(domains_query, {"resume_id": resume_id})
        
        # Format nodes to match expected structure
        formatted_nodes = []
        for n in nodes:
            formatted_nodes.append({
                "id": n['id'],
                "label": n['label'],
                "type": n['type'],
                "domain": n['domain'],
                "confidence": n['confidence'],
                "detectionMethod": n['detectionMethod'],
                "evidence": n['evidence'],
                "graphMetrics": {
                    "centrality": n['centrality'],
                    "clustering": n['clustering'],
                    "pageRank": n['pageRank']
                },
                "roleRelevance": n['roleRelevance']
            })
            
        return {
            "nodes": formatted_nodes,
            "edges": edges,
            "domains": domains
        }
    
    def get_resume_metrics(self, resume_id: str) -> Dict[str, Any]:
        """
        Calculate T-shape metrics for a resume.
        
        Args:
            resume_id: Neo4j element ID of the resume node
            
        Returns:
            Dictionary with depth score, breadth score, and classification
            
        Design rationale:
        - Depth: Maximum expertise level in any single domain
        - Breadth: Number of domains with meaningful coverage
        - Classification: T/I/Π/Dash based on depth/breadth thresholds
        """
        query = """
        MATCH (r:Resume)
        WHERE elementId(r) = $resume_id
        
        MATCH (r)-[:HAS_SKILL]->(s:Skill)
        
        WITH r, s.domain as domain, avg(s.confidence_score) as domainConfidence, count(s) as domainSkillCount
        WITH r,
             max(domainConfidence) as depthScore,
             count(DISTINCT domain) as breadthCount,
             collect({domain: domain, confidence: domainConfidence, skillCount: domainSkillCount}) as domainStats,
             sum(domainSkillCount) as totalSkills
        
        RETURN 
            depthScore * 10 as depthScore,
            breadthCount as breadthScore,
            domainStats,
            totalSkills
        """
        
        result = self.execute_query(query, {"resume_id": resume_id})
        
        if not result:
            logger.warning(f"No metrics found for resume {resume_id}")
            return {
                "depthScore": 0,
                "breadthScore": 0,
                "classification": "Unknown",
                "domainStats": []
            }
        
        metrics = result[0]
        depth_score = metrics.get("depthScore", 0) / 10
        breadth_count = metrics.get("breadthScore", 0)
        domain_stats = metrics.get("domainStats") or []
        total_skills = metrics.get("totalSkills") or 0

        sorted_domains = sorted(domain_stats, key=lambda d: d.get("confidence", 0), reverse=True)
        top1 = sorted_domains[0]["confidence"] if len(sorted_domains) > 0 else 0
        top2 = sorted_domains[1]["confidence"] if len(sorted_domains) > 1 else 0

        if top1 >= 0.8 and top2 >= 0.75:
            classification = "Pi-shaped"
        elif top1 >= 0.8 and breadth_count >= 4:
            classification = "T-shaped"
        elif top1 >= 0.8:
            classification = "I-shaped"
        elif breadth_count >= 4:
            classification = "T-shaped"
        else:
            classification = "I-shaped"

        depth_norm = min(depth_score, 1)
        breadth_norm = min(breadth_count / 10, 1)
        skills_norm = min(total_skills / 40, 1)
        resume_score = round((depth_norm * 50) + (breadth_norm * 30) + (skills_norm * 20), 1)

        return {
            **metrics,
            "classification": classification,
            "resumeScore": resume_score
        }
    
    def get_skill_details(self, skill_id: str) -> Optional[Dict[str, Any]]:
        """
        Get detailed information for a specific skill node.
        
        Args:
            skill_id: Neo4j element ID of the skill node
            
        Returns:
            Skill details including all properties and related skills
        """
        query = """
        MATCH (s:Skill)
        WHERE elementId(s) = $skill_id
        
        // Get related skills via similarity
        OPTIONAL MATCH (s)-[sim:SIMILAR_TO]->(related:Skill)
        
        RETURN 
            elementId(s) as id,
            s.name as name,
            s.domain as domain,
            s.confidence_score as confidence,
            s.detection_method as detectionMethod,
            s.evidence_text as evidence,
            s.betweenness_centrality as centrality,
            s.clustering_coefficient as clustering,
            s.pagerank_score as pageRank,
            s.role_relevance_score as roleRelevance,
            collect({
                id: elementId(related),
                name: related.name,
                similarity: sim.similarity_score
            }) as relatedSkills
        """
        
        result = self.execute_query(query, {"skill_id": skill_id})
        return result[0] if result else None

    def ensure_resume_chunk_schema(self) -> None:
        queries = [
            "CREATE CONSTRAINT resume_chunk_id_unique IF NOT EXISTS FOR (c:Chunk) REQUIRE c.chunk_id IS UNIQUE",
            "CREATE INDEX resume_chunk_resume_id IF NOT EXISTS FOR (c:Chunk) ON (c.resume_id)",
        ]
        for q in queries:
            try:
                self.execute_query(q)
            except Exception as e:
                logger.warning(f"Schema ensure skipped/failed: {e}")

        try:
            self.execute_query(
                "CREATE FULLTEXT INDEX chunkTextIndex IF NOT EXISTS FOR (c:Chunk) ON EACH [c.text]"
            )
        except Exception as e:
            logger.warning(f"Fulltext index ensure skipped/failed: {e}")

    def upsert_resume_chunks(
        self,
        resume_id: str,
        sections: List[Dict[str, Any]],
        chunk_size: int = 2000,
        overlap: int = 200,
    ) -> int:
        self.ensure_resume_chunk_schema()

        self.execute_query(
            "MATCH (c:Chunk {resume_id: $resume_id}) DETACH DELETE c",
            resume_id=resume_id,
        )

        created = 0
        for section in sections:
            section_name = str(section.get("name") or "Full")
            text = str(section.get("text") or "")
            if not text.strip():
                continue

            chunks: List[Dict[str, Any]] = []
            start = 0
            idx = 0
            while start < len(text):
                end = min(start + chunk_size, len(text))
                chunk_text = text[start:end]
                chunk_id = f"{resume_id}::{section_name}::{idx}::{uuid.uuid4().hex}"
                chunks.append(
                    {
                        "chunk_id": chunk_id,
                        "resume_id": resume_id,
                        "section": section_name,
                        "idx": idx,
                        "start": start,
                        "end": end,
                        "text": chunk_text,
                    }
                )
                created += 1
                idx += 1
                if end >= len(text):
                    break
                start = max(0, end - overlap)

            self.execute_query(
                """
                MATCH (r:Resume) WHERE elementId(r) = $resume_id
                UNWIND $chunks AS ch
                MERGE (c:Chunk {chunk_id: ch.chunk_id})
                SET c.resume_id = ch.resume_id,
                    c.section = ch.section,
                    c.idx = ch.idx,
                    c.start = ch.start,
                    c.end = ch.end,
                    c.text = ch.text
                """,
                resume_id=resume_id,
                chunks=chunks,
            )

            self.execute_query(
                """
                MATCH (r:Resume) WHERE elementId(r) = $resume_id
                MATCH (c:Chunk {resume_id: $resume_id, section: $section_name, idx: 0})
                MERGE (r)-[:SECTION {name: $section_name}]->(c)
                """,
                resume_id=resume_id,
                section_name=section_name,
            )

            chunk_ids = [c["chunk_id"] for c in chunks]
            if len(chunk_ids) >= 2:
                self.execute_query(
                    """
                    UNWIND range(0, size($chunk_ids) - 2) AS i
                    MATCH (c1:Chunk {chunk_id: $chunk_ids[i]})
                    MATCH (c2:Chunk {chunk_id: $chunk_ids[i + 1]})
                    MERGE (c1)-[:NEXT]->(c2)
                    """,
                    chunk_ids=chunk_ids,
                )

        return created

    def search_resume_chunks_fulltext(self, resume_id: str, query: str, limit: int = 5) -> List[Dict[str, Any]]:
        self.ensure_resume_chunk_schema()
        try:
            return self.execute_query(
                """
                CALL db.index.fulltext.queryNodes('chunkTextIndex', $query) YIELD node, score
                WHERE node.resume_id = $resume_id
                RETURN node.chunk_id AS chunk_id,
                       node.section AS section,
                       node.idx AS idx,
                       node.text AS text,
                       score AS score
                ORDER BY score DESC
                LIMIT $limit
                """,
                resume_id=resume_id,
                query=query,
                limit=int(limit),
            )
        except Exception:
            q = (query or "").strip().lower()
            if not q:
                return []
            return self.execute_query(
                """
                MATCH (c:Chunk {resume_id: $resume_id})
                WHERE toLower(c.text) CONTAINS $q
                RETURN c.chunk_id AS chunk_id,
                       c.section AS section,
                       c.idx AS idx,
                       c.text AS text,
                       0.0 AS score
                ORDER BY c.section ASC, c.idx ASC
                LIMIT $limit
                """,
                resume_id=resume_id,
                q=q,
                limit=int(limit),
            )

    def get_chunk_window(self, resume_id: str, chunk_id: str, prev_hops: int = 1, next_hops: int = 1) -> List[Dict[str, Any]]:
        prev_hops = max(0, min(int(prev_hops), 5))
        next_hops = max(0, min(int(next_hops), 5))

        query = f"""
        MATCH (c:Chunk {{resume_id: $resume_id, chunk_id: $chunk_id}})
        OPTIONAL MATCH (p:Chunk {{resume_id: $resume_id}})-[:NEXT*0..{prev_hops}]->(c)
        OPTIONAL MATCH (c)-[:NEXT*0..{next_hops}]->(n:Chunk {{resume_id: $resume_id}})
        WITH collect(DISTINCT p) + collect(DISTINCT n) AS chunks
        UNWIND chunks AS ch
        RETURN ch.chunk_id AS chunk_id,
               ch.section AS section,
               ch.idx AS idx,
               ch.text AS text
        ORDER BY section ASC, idx ASC
        """

        return self.execute_query(query, resume_id=resume_id, chunk_id=chunk_id)

    # -----------------------------------------------------------------
    # RAG Pipeline Schema helpers
    # -----------------------------------------------------------------
    def ensure_rag_schema(self) -> None:
        """Ensure Neo4j constraints and indexes for the RAG pipeline exist."""
        rag_schema = [
            "CREATE CONSTRAINT rag_doc_filename IF NOT EXISTS FOR (d:RagDocument) REQUIRE d.filename IS UNIQUE",
            "CREATE CONSTRAINT rag_chunk_id IF NOT EXISTS FOR (c:RagChunk) REQUIRE c.chunk_id IS UNIQUE",
            "CREATE INDEX rag_chunk_section IF NOT EXISTS FOR (c:RagChunk) ON (c.section)",
            "CREATE INDEX rag_chunk_doc IF NOT EXISTS FOR (c:RagChunk) ON (c.filename)",
        ]
        for q in rag_schema:
            try:
                self.execute_query(q)
            except Exception as e:
                logger.debug(f"RAG schema note: {e}")

    def get_rag_document_chunks(self, filename: str) -> List[Dict[str, Any]]:
        """Get all RAG chunks for a document ordered by chunk_index."""
        return self.execute_query(
            """
            MATCH (d:RagDocument {filename: $filename})-[:HAS_CHUNK]->(c:RagChunk)
            RETURN c.chunk_id AS chunk_id,
                   c.text AS text,
                   c.section AS section,
                   c.page AS page,
                   c.chunk_index AS chunk_index,
                   c.filename AS filename,
                   c.embedding_version AS embedding_version
            ORDER BY c.chunk_index ASC
            """,
            filename=filename,
        )

    def get_rag_document_sections(self, filename: str) -> List[Dict[str, Any]]:
        """Get sections for a RAG document with chunk counts."""
        return self.execute_query(
            """
            MATCH (d:RagDocument {filename: $filename})-[:HAS_SECTION]->(s:RagSection)
            OPTIONAL MATCH (s)<-[:IN_SECTION]-(c:RagChunk)
            RETURN s.name AS name,
                   s.page AS page,
                   count(c) AS chunk_count
            ORDER BY s.page ASC
            """,
            filename=filename,
        )

    def store_rag_extracted_skills(
        self,
        filename: str,
        resume_id: str,
        skills: List[Dict[str, Any]],
    ) -> int:
        """
        Store RAG-extracted skills into the existing Resume→Skill graph.
        Links skills to both the Resume node and the originating RagChunk.
        Returns number of skills stored.
        """
        stored = 0
        for skill in skills:
            try:
                # Create Skill and link to Resume
                self.execute_query(
                    """
                    MATCH (r:Resume) WHERE elementId(r) = $resume_id
                    MERGE (s:Skill {name: $name})
                    ON CREATE SET s.domain = $domain,
                                  s.confidence_score = $confidence,
                                  s.detection_method = $method,
                                  s.evidence_text = $evidence
                    ON MATCH SET s.confidence_score = CASE
                        WHEN s.confidence_score < $confidence THEN $confidence
                        ELSE s.confidence_score END
                    MERGE (r)-[:HAS_SKILL]->(s)
                    """,
                    resume_id=resume_id,
                    name=skill.get("name", skill.get("skill", "")),
                    domain=skill.get("domain", "Other"),
                    confidence=float(skill.get("confidence", 0.5)),
                    method=skill.get("detection_method", "rag_grounded"),
                    evidence=skill.get("evidence", [""])[:3] if isinstance(skill.get("evidence"), list) else [str(skill.get("evidence", ""))],
                )

                # Link Skill → RagChunk provenance (traceability)
                chunk_id = skill.get("chunk_id", "")
                if chunk_id:
                    self.execute_query(
                        """
                        MATCH (s:Skill {name: $name})
                        MATCH (c:RagChunk {chunk_id: $chunk_id})
                        MERGE (s)-[:EXTRACTED_FROM]->(c)
                        """,
                        name=skill.get("name", skill.get("skill", "")),
                        chunk_id=chunk_id,
                    )

                stored += 1
            except Exception as e:
                logger.warning(f"Failed to store skill '{skill.get('name', '?')}': {e}")

        logger.info(f"Stored {stored}/{len(skills)} RAG-extracted skills for resume {resume_id}")
        return stored


# Singleton instance for application-wide use
_connector_instance: Optional[Neo4jConnector] = None


def get_connector() -> Neo4jConnector:
    """
    Get or create the singleton Neo4j connector instance.
    
    Design rationale:
    - Singleton pattern ensures single connection pool across application
    - Lazy initialization (only connects when first needed)
    - Reads configuration from environment variables
    """
    global _connector_instance
    
    if _connector_instance is None:
        uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
        user = os.getenv("NEO4J_USER", "neo4j")
        password = os.getenv("NEO4J_PASSWORD", "password")
        
        _connector_instance = Neo4jConnector(uri, user, password)
    
    return _connector_instance


def close_connector():
    """Close the singleton connector instance."""
    global _connector_instance
    if _connector_instance:
        _connector_instance.close()
        _connector_instance = None
