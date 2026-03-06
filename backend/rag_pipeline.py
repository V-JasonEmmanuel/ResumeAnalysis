"""
RAG Pipeline: Hallucination-Safe Retrieval-Augmented Generation
================================================================
Implements the complete 9-step RAG workflow:
  1. Load PDF → Understand Structure (layout-aware parsing)
  2. Break Long Text into Chunks (sentence/paragraph-aware, sliding window)
  3. Store Each Chunk as a Node in Neo4j (:Document, :Chunk, :Section)
  4. Convert Chunks into Vectors (OpenAI embeddings, normalized)
  5. Build Vector Index for Similarity Search (cosine, top-K)
  6. User Query Processing (embed, normalize, optional rewrite)
  7. Retrieve Relevant Chunks (vector similarity + threshold)
  8. LLM Answers Using ONLY Retrieved Chunks (strict grounding)
  9. Hallucination Blocking (context-only, refusal, post-validation)

Integration rule: This module NEVER renders graphs. It outputs validated
skill lists, document summaries, and skill→domain mappings only.
"""

import os
import re
import json
import uuid
import math
import logging
import hashlib
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime

import numpy as np
from PyPDF2 import PdfReader

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
EMBEDDING_MODEL = "text-embedding-3-small"
EMBEDDING_VERSION = "openai-text-embedding-3-small-v1"
EMBEDDING_DIM = 1536
LLM_MODEL = "gpt-3.5-turbo"
CHUNK_TOKEN_TARGET = 400          # 300-500 token sweet spot
CHUNK_CHAR_SIZE = CHUNK_TOKEN_TARGET * 4  # rough chars-per-token
CHUNK_OVERLAP_TOKENS = 75         # 50-100 token overlap
CHUNK_OVERLAP_CHARS = CHUNK_OVERLAP_TOKENS * 4
SIMILARITY_THRESHOLD = 0.72       # minimum cosine similarity for retrieval
TOP_K_DEFAULT = 8
HALLUCINATION_CONFIDENCE_FLOOR = 0.55

# Resume section headings (case-insensitive matching)
SECTION_HEADINGS = [
    "summary", "objective", "profile", "about", "overview",
    "experience", "work experience", "professional experience",
    "employment history", "career history",
    "education", "academic background",
    "skills", "technical skills", "core competencies", "proficiencies",
    "projects", "key projects", "personal projects",
    "certifications", "certificates", "licenses",
    "publications", "research", "papers",
    "achievements", "awards", "honors",
    "languages", "interests", "hobbies",
    "references", "volunteer", "training",
]


# ============================================================================
# 1. Document Ingestion & Layout-Aware Parsing
# ============================================================================

def extract_pdf_structured(pdf_path: str) -> Dict[str, Any]:
    """
    Extract text from a PDF with layout-aware parsing.
    Returns structured document with per-page text, detected sections,
    and metadata (page number, section name, title).
    """
    reader = PdfReader(pdf_path)
    filename = os.path.basename(pdf_path)
    pages: List[Dict[str, Any]] = []
    full_text_parts: List[str] = []

    for page_num, page in enumerate(reader.pages, start=1):
        raw = page.extract_text() or ""
        cleaned = _clean_page_text(raw)
        if cleaned.strip():
            pages.append({
                "page": page_num,
                "text": cleaned,
            })
            full_text_parts.append(cleaned)

    full_text = "\n".join(full_text_parts)

    # Detect sections from the full text
    sections = _detect_sections(full_text, pages)

    # Infer document title (first non-empty, non-heading line)
    title = _infer_title(full_text)

    return {
        "filename": filename,
        "title": title,
        "full_text": full_text,
        "pages": pages,
        "sections": sections,
        "total_pages": len(reader.pages),
        "extracted_at": datetime.utcnow().isoformat(),
    }


def _clean_page_text(text: str) -> str:
    """Normalize whitespace, strip stray control chars."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[^\S\n]+", " ", text)          # collapse horizontal whitespace
    text = re.sub(r"\n{3,}", "\n\n", text)          # max 2 consecutive newlines
    return text.strip()


def _infer_title(text: str) -> str:
    """Heuristic: first meaningful line is likely the candidate name / title."""
    for line in text.split("\n"):
        line = line.strip()
        if len(line) > 2 and not line.endswith(":"):
            return line[:120]
    return "Untitled Document"


def _detect_sections(full_text: str, pages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Detect resume sections by matching heading patterns.
    Returns list of {name, text, page, start_char, end_char}.
    """
    heading_pattern = re.compile(
        r"^(" + "|".join(re.escape(h) for h in SECTION_HEADINGS) + r")\s*:?\s*$",
        re.IGNORECASE | re.MULTILINE,
    )

    matches = list(heading_pattern.finditer(full_text))
    sections: List[Dict[str, Any]] = []

    if not matches:
        # No headings found – treat the whole doc as one section
        page_num = pages[0]["page"] if pages else 1
        return [{
            "name": "Full Document",
            "text": full_text.strip(),
            "page": page_num,
            "start_char": 0,
            "end_char": len(full_text),
        }]

    # Any text *before* the first heading is a preamble (often Summary / name)
    if matches[0].start() > 0:
        preamble = full_text[: matches[0].start()].strip()
        if preamble:
            sections.append({
                "name": "Header",
                "text": preamble,
                "page": _char_to_page(0, pages, full_text),
                "start_char": 0,
                "end_char": matches[0].start(),
            })

    for i, m in enumerate(matches):
        name = m.group(1).strip().title()
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(full_text)
        section_text = full_text[start:end].strip()
        if section_text:
            sections.append({
                "name": name,
                "text": section_text,
                "page": _char_to_page(m.start(), pages, full_text),
                "start_char": start,
                "end_char": end,
            })

    return sections


def _char_to_page(char_offset: int, pages: List[Dict[str, Any]], full_text: str) -> int:
    """Map a character offset in full_text back to the originating page number."""
    running = 0
    for pg in pages:
        running += len(pg["text"]) + 1  # +1 for the join newline
        if char_offset < running:
            return pg["page"]
    return pages[-1]["page"] if pages else 1


# ============================================================================
# 2. Text Chunking (recursive, sentence-boundary, paragraph-aware, sliding)
# ============================================================================

def chunk_document(document: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Break the structured document into chunks with metadata.
    Uses paragraph-aware → sentence-boundary → sliding window strategy.
    Each chunk carries: text, section, page, chunk_index, doc metadata.
    Target: 300-500 tokens (~1200-2000 chars), overlap 50-100 tokens.
    """
    chunks: List[Dict[str, Any]] = []
    global_idx = 0

    for section in document["sections"]:
        section_chunks = _chunk_section_text(
            section["text"],
            chunk_size=CHUNK_CHAR_SIZE,
            overlap=CHUNK_OVERLAP_CHARS,
        )
        for local_idx, chunk_text in enumerate(section_chunks):
            chunk_id = f"{document['filename']}::{section['name']}::{global_idx}::{uuid.uuid4().hex[:8]}"
            chunks.append({
                "chunk_id": chunk_id,
                "text": chunk_text.strip(),
                "section": section["name"],
                "page": section["page"],
                "chunk_index": global_idx,
                "local_index": local_idx,
                "filename": document["filename"],
                "total_pages": document["total_pages"],
                "embedding_version": EMBEDDING_VERSION,
                "token_estimate": _estimate_tokens(chunk_text),
            })
            global_idx += 1

    logger.info(f"Created {len(chunks)} chunks from '{document['filename']}' "
                f"({document['total_pages']} pages, {len(document['sections'])} sections)")
    return chunks


def _chunk_section_text(text: str, chunk_size: int, overlap: int) -> List[str]:
    """
    Recursive chunking strategy:
      1. Split by paragraphs (double newline).
      2. If a paragraph exceeds chunk_size, split by sentences.
      3. If a sentence exceeds chunk_size, fall back to sliding window.
    Merge small consecutive paragraphs into a single chunk if they fit.
    """
    if not text or not text.strip():
        return []

    paragraphs = re.split(r"\n\s*\n", text)
    paragraphs = [p.strip() for p in paragraphs if p.strip()]

    raw_chunks: List[str] = []
    buffer = ""

    for para in paragraphs:
        if len(para) > chunk_size:
            # Flush buffer first
            if buffer.strip():
                raw_chunks.append(buffer.strip())
                buffer = ""
            # Split long paragraph by sentences
            sentences = _split_sentences(para)
            sent_buffer = ""
            for sent in sentences:
                if len(sent) > chunk_size:
                    if sent_buffer.strip():
                        raw_chunks.append(sent_buffer.strip())
                        sent_buffer = ""
                    # Sliding window on very long sentence
                    raw_chunks.extend(_sliding_window(sent, chunk_size, overlap))
                elif len(sent_buffer) + len(sent) + 1 > chunk_size:
                    if sent_buffer.strip():
                        raw_chunks.append(sent_buffer.strip())
                    sent_buffer = sent
                else:
                    sent_buffer = (sent_buffer + " " + sent).strip()
            if sent_buffer.strip():
                raw_chunks.append(sent_buffer.strip())
        elif len(buffer) + len(para) + 2 > chunk_size:
            if buffer.strip():
                raw_chunks.append(buffer.strip())
            buffer = para
        else:
            buffer = (buffer + "\n\n" + para).strip()

    if buffer.strip():
        raw_chunks.append(buffer.strip())

    # Apply overlap between consecutive chunks for context continuity
    if len(raw_chunks) <= 1:
        return raw_chunks

    overlapped: List[str] = []
    for i, chunk in enumerate(raw_chunks):
        if i == 0:
            overlapped.append(chunk)
        else:
            # Prepend tail of previous chunk as overlap
            prev = raw_chunks[i - 1]
            tail = prev[-overlap:] if len(prev) > overlap else prev
            merged = (tail + " " + chunk).strip()
            # Ensure we don't exceed max size too much
            if len(merged) > chunk_size * 1.3:
                overlapped.append(chunk)
            else:
                overlapped.append(merged)

    return overlapped


def _split_sentences(text: str) -> List[str]:
    """Split text into sentences using regex."""
    sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z])", text)
    return [s.strip() for s in sentences if s.strip()]


def _sliding_window(text: str, window: int, step: int) -> List[str]:
    """Fall-back sliding window for very long text."""
    chunks = []
    start = 0
    while start < len(text):
        end = min(start + window, len(text))
        chunks.append(text[start:end])
        if end >= len(text):
            break
        start += window - step
    return chunks


def _estimate_tokens(text: str) -> int:
    """Rough token estimate: ~4 chars per token for English."""
    return max(1, len(text) // 4)


# ============================================================================
# 3 & 4. Store Chunks in Neo4j + Generate Embeddings
# ============================================================================

class RAGPipeline:
    """
    Orchestrates the full RAG pipeline: ingest → chunk → embed → store → retrieve → answer.
    Uses OpenAI for embeddings and LLM, Neo4j for graph + vector storage.
    """

    def __init__(self):
        self.openai_api_key = os.getenv("OPENAI_API_KEY")
        if not self.openai_api_key:
            raise RuntimeError(
                "OPENAI_API_KEY is required for RAG pipeline. "
                "Set it in backend/.env"
            )

        self.neo4j_uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
        self.neo4j_user = os.getenv("NEO4J_USER", "neo4j")
        self.neo4j_password = os.getenv("NEO4J_PASSWORD", "password")
        self.llm_model = os.getenv("OPENAI_MODEL", LLM_MODEL)
        self.embedding_model = os.getenv("OPENAI_EMBEDDING_MODEL", EMBEDDING_MODEL)

        # Lazy imports to avoid slowing down startup
        from neo4j import GraphDatabase
        self._driver = GraphDatabase.driver(
            self.neo4j_uri,
            auth=(self.neo4j_user, self.neo4j_password),
        )
        self._ensure_schema()
        logger.info("RAGPipeline initialized")

    # ------------------------------------------------------------------
    # Neo4j Schema
    # ------------------------------------------------------------------
    def _ensure_schema(self):
        """Create constraints, indexes, and vector index if not present."""
        schema_queries = [
            "CREATE CONSTRAINT rag_doc_filename IF NOT EXISTS FOR (d:RagDocument) REQUIRE d.filename IS UNIQUE",
            "CREATE CONSTRAINT rag_chunk_id IF NOT EXISTS FOR (c:RagChunk) REQUIRE c.chunk_id IS UNIQUE",
            "CREATE INDEX rag_chunk_section IF NOT EXISTS FOR (c:RagChunk) ON (c.section)",
            "CREATE INDEX rag_chunk_doc IF NOT EXISTS FOR (c:RagChunk) ON (c.filename)",
        ]
        with self._driver.session() as session:
            for q in schema_queries:
                try:
                    session.run(q)
                except Exception as e:
                    logger.debug(f"Schema query note: {e}")

        # Vector index for cosine similarity
        try:
            with self._driver.session() as session:
                session.run(
                    f"""
                    CREATE VECTOR INDEX ragChunkEmbeddings IF NOT EXISTS
                    FOR (c:RagChunk) ON (c.embedding)
                    OPTIONS {{
                        indexConfig: {{
                            `vector.dimensions`: {EMBEDDING_DIM},
                            `vector.similarity_function`: 'cosine'
                        }}
                    }}
                    """
                )
            logger.info("Vector index 'ragChunkEmbeddings' ensured")
        except Exception as e:
            logger.warning(f"Vector index creation note: {e}")

        # Fulltext index for hybrid keyword search
        try:
            with self._driver.session() as session:
                session.run(
                    "CREATE FULLTEXT INDEX ragChunkText IF NOT EXISTS "
                    "FOR (c:RagChunk) ON EACH [c.text]"
                )
        except Exception as e:
            logger.debug(f"Fulltext index note: {e}")

    # ------------------------------------------------------------------
    # Embedding Generation (Step 4)
    # ------------------------------------------------------------------
    def _generate_embeddings(self, texts: List[str]) -> List[List[float]]:
        """
        Generate normalized dense embeddings via OpenAI API.
        Handles batching for large input lists.
        """
        import urllib.request

        all_embeddings: List[List[float]] = []
        batch_size = 100  # OpenAI allows up to 2048 inputs but keep reasonable

        for i in range(0, len(texts), batch_size):
            batch = texts[i: i + batch_size]
            body = {
                "model": self.embedding_model,
                "input": batch,
            }
            base_url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
            req = urllib.request.Request(
                f"{base_url}/embeddings",
                data=json.dumps(body).encode("utf-8"),
                headers={
                    "Authorization": f"Bearer {self.openai_api_key}",
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = json.loads(resp.read().decode("utf-8"))

            for item in sorted(data["data"], key=lambda x: x["index"]):
                vec = np.array(item["embedding"], dtype=np.float32)
                # L2 normalize
                norm = np.linalg.norm(vec)
                if norm > 0:
                    vec = vec / norm
                all_embeddings.append(vec.tolist())

        return all_embeddings

    def _generate_single_embedding(self, text: str) -> List[float]:
        """Generate a single normalized embedding."""
        return self._generate_embeddings([text])[0]

    # ------------------------------------------------------------------
    # Step 1-5: Full Ingest Pipeline
    # ------------------------------------------------------------------
    def ingest_pdf(self, pdf_path: str) -> Dict[str, Any]:
        """
        Full pipeline: PDF → parse → chunk → embed → store in Neo4j.
        Returns ingest summary.
        """
        # Step 1: Parse
        document = extract_pdf_structured(pdf_path)

        # Step 2: Chunk
        chunks = chunk_document(document)

        if not chunks:
            return {
                "filename": document["filename"],
                "status": "empty",
                "chunk_count": 0,
                "message": "No extractable text found in PDF",
            }

        # Step 4: Generate embeddings
        texts = [c["text"] for c in chunks]
        logger.info(f"Generating embeddings for {len(texts)} chunks...")
        embeddings = self._generate_embeddings(texts)

        # Steps 3 & 5: Store in Neo4j with embeddings
        self._store_in_neo4j(document, chunks, embeddings)

        return {
            "filename": document["filename"],
            "title": document["title"],
            "status": "success",
            "total_pages": document["total_pages"],
            "sections": [s["name"] for s in document["sections"]],
            "chunk_count": len(chunks),
            "embedding_version": EMBEDDING_VERSION,
            "ingested_at": datetime.utcnow().isoformat(),
        }

    def _store_in_neo4j(
        self,
        document: Dict[str, Any],
        chunks: List[Dict[str, Any]],
        embeddings: List[List[float]],
    ):
        """Store Document, Section, and Chunk nodes with relationships."""
        filename = document["filename"]

        with self._driver.session() as session:
            # Create/update Document node
            session.run(
                """
                MERGE (d:RagDocument {filename: $filename})
                SET d.title       = $title,
                    d.total_pages = $total_pages,
                    d.ingested_at = datetime(),
                    d.embedding_version = $emb_ver
                """,
                filename=filename,
                title=document["title"],
                total_pages=document["total_pages"],
                emb_ver=EMBEDDING_VERSION,
            )

            # Create Section nodes
            for section in document["sections"]:
                session.run(
                    """
                    MERGE (s:RagSection {name: $name, filename: $filename})
                    SET s.page = $page
                    WITH s
                    MATCH (d:RagDocument {filename: $filename})
                    MERGE (d)-[:HAS_SECTION]->(s)
                    """,
                    name=section["name"],
                    filename=filename,
                    page=section["page"],
                )

            # Delete old chunks for this document (re-ingest)
            session.run(
                "MATCH (c:RagChunk {filename: $filename}) DETACH DELETE c",
                filename=filename,
            )

            # Create chunk nodes in batches
            batch_size = 50
            for i in range(0, len(chunks), batch_size):
                batch_chunks = chunks[i: i + batch_size]
                batch_embeddings = embeddings[i: i + batch_size]

                params = []
                for chunk, emb in zip(batch_chunks, batch_embeddings):
                    params.append({
                        "chunk_id": chunk["chunk_id"],
                        "text": chunk["text"],
                        "section": chunk["section"],
                        "page": chunk["page"],
                        "chunk_index": chunk["chunk_index"],
                        "filename": chunk["filename"],
                        "embedding_version": chunk["embedding_version"],
                        "token_estimate": chunk["token_estimate"],
                        "embedding": emb,
                    })

                session.run(
                    """
                    UNWIND $params AS p
                    CREATE (c:RagChunk {
                        chunk_id: p.chunk_id,
                        text: p.text,
                        section: p.section,
                        page: p.page,
                        chunk_index: p.chunk_index,
                        filename: p.filename,
                        embedding_version: p.embedding_version,
                        token_estimate: p.token_estimate,
                        embedding: p.embedding
                    })
                    """,
                    params=params,
                )

            # Create relationships: (Document)-[:HAS_CHUNK]->(Chunk)
            session.run(
                """
                MATCH (d:RagDocument {filename: $filename})
                MATCH (c:RagChunk {filename: $filename})
                MERGE (d)-[:HAS_CHUNK]->(c)
                """,
                filename=filename,
            )

            # Create relationships: (Chunk)-[:IN_SECTION]->(Section)
            session.run(
                """
                MATCH (c:RagChunk {filename: $filename})
                MATCH (s:RagSection {name: c.section, filename: $filename})
                MERGE (c)-[:IN_SECTION]->(s)
                """,
                filename=filename,
            )

            # Create NEXT relationships for chunk ordering
            session.run(
                """
                MATCH (c:RagChunk {filename: $filename})
                WITH c ORDER BY c.chunk_index ASC
                WITH collect(c) AS chunks
                UNWIND range(0, size(chunks)-2) AS i
                WITH chunks[i] AS c1, chunks[i+1] AS c2
                MERGE (c1)-[:NEXT_CHUNK]->(c2)
                """,
                filename=filename,
            )

        logger.info(f"Stored {len(chunks)} chunks in Neo4j for '{filename}'")

    # ------------------------------------------------------------------
    # Step 5: Vector Search
    # ------------------------------------------------------------------
    def _vector_search(
        self,
        query_embedding: List[float],
        top_k: int = TOP_K_DEFAULT,
        filename: Optional[str] = None,
        score_threshold: float = SIMILARITY_THRESHOLD,
    ) -> List[Dict[str, Any]]:
        """
        Perform cosine similarity search on chunk embeddings in Neo4j.
        Returns chunks sorted by similarity score, filtered by threshold.
        """
        where_clause = ""
        params: Dict[str, Any] = {
            "query_embedding": query_embedding,
            "top_k": top_k,
        }

        if filename:
            where_clause = "WHERE node.filename = $filename"
            params["filename"] = filename

        query = f"""
        CALL db.index.vector.queryNodes('ragChunkEmbeddings', $top_k, $query_embedding)
        YIELD node, score
        {where_clause}
        RETURN node.chunk_id AS chunk_id,
               node.text AS text,
               node.section AS section,
               node.page AS page,
               node.chunk_index AS chunk_index,
               node.filename AS filename,
               score AS similarity_score
        ORDER BY score DESC
        """

        with self._driver.session() as session:
            result = session.run(query, params)
            records = [dict(r) for r in result]

        # Apply score threshold
        filtered = [r for r in records if r["similarity_score"] >= score_threshold]

        if not filtered and records:
            # If all results are below threshold, return top result with a warning
            logger.warning(
                f"All {len(records)} results below threshold {score_threshold}. "
                f"Best score: {records[0]['similarity_score']:.4f}"
            )

        return filtered

    def _keyword_search(
        self,
        query: str,
        top_k: int = TOP_K_DEFAULT,
        filename: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Fulltext keyword search as fallback / hybrid component."""
        where_clause = ""
        params: Dict[str, Any] = {"query": query, "top_k": top_k}

        if filename:
            where_clause = "AND node.filename = $filename"
            params["filename"] = filename

        cypher = f"""
        CALL db.index.fulltext.queryNodes('ragChunkText', $query)
        YIELD node, score
        WHERE score > 0.5 {where_clause}
        RETURN node.chunk_id AS chunk_id,
               node.text AS text,
               node.section AS section,
               node.page AS page,
               node.chunk_index AS chunk_index,
               node.filename AS filename,
               score AS similarity_score
        ORDER BY score DESC
        LIMIT $top_k
        """

        try:
            with self._driver.session() as session:
                result = session.run(cypher, params)
                return [dict(r) for r in result]
        except Exception as e:
            logger.warning(f"Keyword search failed: {e}")
            return []

    def _hybrid_search(
        self,
        query: str,
        query_embedding: List[float],
        top_k: int = TOP_K_DEFAULT,
        filename: Optional[str] = None,
        score_threshold: float = SIMILARITY_THRESHOLD,
    ) -> List[Dict[str, Any]]:
        """
        Hybrid retrieval: combine vector similarity + keyword search.
        Deduplicate by chunk_id, keeping the higher score.
        """
        vector_results = self._vector_search(
            query_embedding, top_k=top_k, filename=filename, score_threshold=score_threshold
        )
        keyword_results = self._keyword_search(query, top_k=top_k, filename=filename)

        # Merge, dedup by chunk_id
        seen: Dict[str, Dict[str, Any]] = {}
        for r in vector_results:
            cid = r["chunk_id"]
            if cid not in seen or r["similarity_score"] > seen[cid]["similarity_score"]:
                seen[cid] = r

        for r in keyword_results:
            cid = r["chunk_id"]
            if cid not in seen:
                # Discount keyword-only scores slightly
                r["similarity_score"] = r["similarity_score"] * 0.8
                seen[cid] = r

        merged = sorted(seen.values(), key=lambda x: x["similarity_score"], reverse=True)
        return merged[:top_k]

    # ------------------------------------------------------------------
    # Graph-Aware Context Expansion
    # ------------------------------------------------------------------
    def _expand_context_graph(
        self,
        chunk_ids: List[str],
        hops: int = 1,
    ) -> List[Dict[str, Any]]:
        """
        GraphRAG: expand retrieved chunks by following NEXT_CHUNK relationships
        to gather surrounding context. This provides hierarchical
        Document → Section → Chunk context.
        """
        if not chunk_ids:
            return []

        query = f"""
        UNWIND $chunk_ids AS cid
        MATCH (c:RagChunk {{chunk_id: cid}})
        OPTIONAL MATCH (c)-[:NEXT_CHUNK*0..{hops}]->(after:RagChunk)
        OPTIONAL MATCH (before:RagChunk)-[:NEXT_CHUNK*0..{hops}]->(c)
        WITH collect(DISTINCT c) + collect(DISTINCT after) + collect(DISTINCT before) AS all_chunks
        UNWIND all_chunks AS ch
        WITH DISTINCT ch
        WHERE ch IS NOT NULL
        RETURN ch.chunk_id AS chunk_id,
               ch.text AS text,
               ch.section AS section,
               ch.page AS page,
               ch.chunk_index AS chunk_index,
               ch.filename AS filename
        ORDER BY ch.chunk_index ASC
        """

        with self._driver.session() as session:
            result = session.run(query, chunk_ids=chunk_ids)
            return [dict(r) for r in result]

    # ------------------------------------------------------------------
    # Step 6: Query Processing
    # ------------------------------------------------------------------
    def _process_query(self, question: str) -> Tuple[str, List[float]]:
        """
        Process user query: optionally rewrite for retrieval clarity,
        then generate normalized embedding.
        """
        # Simple query cleaning
        cleaned = question.strip()
        if not cleaned:
            raise ValueError("Empty query")

        # Generate query embedding
        query_embedding = self._generate_single_embedding(cleaned)

        return cleaned, query_embedding

    # ------------------------------------------------------------------
    # Step 7: Retrieve Relevant Chunks
    # ------------------------------------------------------------------
    def retrieve(
        self,
        question: str,
        filename: Optional[str] = None,
        top_k: int = TOP_K_DEFAULT,
        use_graph_expansion: bool = True,
        score_threshold: float = SIMILARITY_THRESHOLD,
    ) -> List[Dict[str, Any]]:
        """
        Full retrieval pipeline: embed query → hybrid search → optional graph expansion.
        Returns list of chunk dicts sorted by relevance.
        """
        cleaned_query, query_embedding = self._process_query(question)

        # Hybrid vector + keyword retrieval
        chunks = self._hybrid_search(
            cleaned_query,
            query_embedding,
            top_k=top_k,
            filename=filename,
            score_threshold=score_threshold,
        )

        if not chunks:
            logger.info(f"No chunks found for query: '{cleaned_query}'")
            return []

        # Graph expansion for additional context
        if use_graph_expansion and chunks:
            chunk_ids = [c["chunk_id"] for c in chunks]
            expanded = self._expand_context_graph(chunk_ids, hops=1)
            # Merge expanded chunks
            seen = {c["chunk_id"] for c in chunks}
            for ec in expanded:
                if ec["chunk_id"] not in seen:
                    ec["similarity_score"] = 0.0  # no direct similarity score
                    chunks.append(ec)
                    seen.add(ec["chunk_id"])

        return chunks

    # ------------------------------------------------------------------
    # Step 8: LLM Answer Generation (Strict Grounding)
    # ------------------------------------------------------------------
    def answer_question(
        self,
        question: str,
        filename: Optional[str] = None,
        top_k: int = TOP_K_DEFAULT,
        mode: str = "classic",  # classic | graphrag | hierarchical
    ) -> Dict[str, Any]:
        """
        Retrieve chunks and generate a grounded answer.
        Modes:
          - classic: standard RAG (chunks only)
          - graphrag: chunks + graph neighbor context
          - hierarchical: document → section → chunk context
        """
        chunks = self.retrieve(
            question,
            filename=filename,
            top_k=top_k,
            use_graph_expansion=(mode in ("graphrag", "hierarchical")),
        )

        if not chunks:
            return {
                "answer": "Information not found in the document.",
                "source_chunks": [],
                "confidence": 0.0,
                "grounded": True,
                "mode": mode,
            }

        # Build context string with chunk citations
        context_parts = []
        for i, chunk in enumerate(chunks):
            citation = f"[Chunk {i+1} | Section: {chunk.get('section', 'Unknown')} | Page: {chunk.get('page', '?')}]"
            context_parts.append(f"{citation}\n{chunk['text']}")

        context = "\n\n---\n\n".join(context_parts)

        # Hierarchical mode: prepend section-level summary
        if mode == "hierarchical" and chunks:
            sections_involved = list({c.get("section", "Unknown") for c in chunks})
            context = f"Sections referenced: {', '.join(sections_involved)}\n\n{context}"

        # Strict grounding prompt
        system_prompt = (
            "You are a precise, factual assistant. You MUST answer using ONLY the "
            "provided context below. Follow these rules strictly:\n"
            "1. Use ONLY information explicitly stated in the context.\n"
            "2. If the context does not contain sufficient information to answer, "
            "respond EXACTLY with: \"Information not found in the document.\"\n"
            "3. Do NOT use any external knowledge, assumptions, or inferences.\n"
            "4. Do NOT invent, hallucinate, or speculate about any facts.\n"
            "5. When listing skills or qualifications, include ONLY those explicitly "
            "mentioned in the context.\n"
            "6. Cite which section the information comes from when possible.\n"
            "7. Keep answers concise and factual."
        )

        user_prompt = f"Context:\n{context}\n\nQuestion: {question}\n\nAnswer:"

        # Call OpenAI
        answer_text = self._call_llm(system_prompt, user_prompt)

        # Step 9: Hallucination blocking - post-answer validation
        validation = self._validate_answer(answer_text, chunks, question)

        return {
            "answer": validation["final_answer"],
            "source_chunks": [
                {
                    "chunk_id": c["chunk_id"],
                    "text": c["text"][:500],
                    "section": c.get("section"),
                    "page": c.get("page"),
                    "similarity_score": c.get("similarity_score", 0.0),
                }
                for c in chunks[:10]
            ],
            "confidence": validation["confidence"],
            "grounded": validation["grounded"],
            "mode": mode,
            "chunks_retrieved": len(chunks),
            "validation": validation.get("flags", []),
        }

    def _call_llm(self, system_prompt: str, user_prompt: str) -> str:
        """Call OpenAI chat completions API."""
        import urllib.request

        base_url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")

        body = {
            "model": self.llm_model,
            "temperature": 0.1,  # low temperature for factual answers
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }

        req = urllib.request.Request(
            f"{base_url}/chat/completions",
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.openai_api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )

        with urllib.request.urlopen(req, timeout=45) as resp:
            data = json.loads(resp.read().decode("utf-8"))

        content = (data.get("choices") or [{}])[0].get("message", {}).get("content", "")
        return content.strip()

    # ------------------------------------------------------------------
    # Step 9: Hallucination Blocking & Post-Validation
    # ------------------------------------------------------------------
    def _validate_answer(
        self,
        answer: str,
        chunks: List[Dict[str, Any]],
        question: str,
    ) -> Dict[str, Any]:
        """
        Post-answer validation to block hallucinations:
          - Answer-to-context alignment check
          - Confidence scoring based on chunk similarity scores
          - Refusal detection
          - Skill mention verification against chunks
        """
        flags: List[str] = []
        answer_lower = answer.lower()

        # Check for model refusal
        refusal_phrases = [
            "information not found",
            "not found in the document",
            "i don't have enough information",
            "cannot find",
            "no relevant information",
            "not mentioned in the",
            "not present in the",
        ]
        is_refusal = any(phrase in answer_lower for phrase in refusal_phrases)

        if is_refusal:
            return {
                "final_answer": "Information not found in the document.",
                "confidence": 0.0,
                "grounded": True,
                "flags": ["model_refused_insufficient_context"],
            }

        # Calculate confidence from chunk similarity scores
        chunk_scores = [c.get("similarity_score", 0.0) for c in chunks if c.get("similarity_score", 0.0) > 0]
        avg_score = sum(chunk_scores) / len(chunk_scores) if chunk_scores else 0.0
        max_score = max(chunk_scores) if chunk_scores else 0.0
        confidence = round(min(0.99, (avg_score * 0.6 + max_score * 0.4)), 3)

        # Answer-to-context alignment: check that key terms from answer exist in chunks
        context_text = " ".join(c["text"].lower() for c in chunks)

        # Extract potential factual claims (proper nouns, numbers, technical terms)
        answer_terms = set(re.findall(r'\b[A-Z][a-zA-Z+#.]{2,}\b', answer))
        ungrounded_terms = []
        for term in answer_terms:
            if term.lower() not in context_text:
                ungrounded_terms.append(term)

        if len(ungrounded_terms) > 3:
            flags.append(f"potential_hallucination: {len(ungrounded_terms)} ungrounded terms")
            confidence = min(confidence, HALLUCINATION_CONFIDENCE_FLOOR)

        if confidence < HALLUCINATION_CONFIDENCE_FLOOR:
            flags.append("low_confidence_answer")
            return {
                "final_answer": (
                    "Information not found in the document. "
                    "The available context does not contain sufficient information to answer this question reliably."
                ),
                "confidence": confidence,
                "grounded": False,
                "flags": flags,
            }

        if ungrounded_terms:
            flags.append(f"minor_ungrounded_terms: {', '.join(ungrounded_terms[:5])}")

        return {
            "final_answer": answer,
            "confidence": confidence,
            "grounded": len(ungrounded_terms) <= 3,
            "flags": flags,
        }

    # ------------------------------------------------------------------
    # Document Management
    # ------------------------------------------------------------------
    def list_documents(self) -> List[Dict[str, Any]]:
        """List all ingested RAG documents."""
        with self._driver.session() as session:
            result = session.run(
                """
                MATCH (d:RagDocument)
                OPTIONAL MATCH (d)-[:HAS_CHUNK]->(c:RagChunk)
                RETURN d.filename AS filename,
                       d.title AS title,
                       d.total_pages AS total_pages,
                       d.ingested_at AS ingested_at,
                       d.embedding_version AS embedding_version,
                       count(c) AS chunk_count
                ORDER BY d.ingested_at DESC
                """
            )
            return [dict(r) for r in result]

    def delete_document(self, filename: str) -> bool:
        """Delete a document and all associated nodes."""
        try:
            with self._driver.session() as session:
                session.run(
                    """
                    MATCH (d:RagDocument {filename: $filename})
                    OPTIONAL MATCH (d)-[:HAS_SECTION]->(s:RagSection)
                    OPTIONAL MATCH (d)-[:HAS_CHUNK]->(c:RagChunk)
                    DETACH DELETE d, s, c
                    """,
                    filename=filename,
                )
            logger.info(f"Deleted document '{filename}' and all associated nodes")
            return True
        except Exception as e:
            logger.error(f"Failed to delete document '{filename}': {e}")
            return False

    def get_document_sections(self, filename: str) -> List[Dict[str, Any]]:
        """Get all sections for a document."""
        with self._driver.session() as session:
            result = session.run(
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
            return [dict(r) for r in result]

    def close(self):
        """Close Neo4j connection."""
        if self._driver:
            self._driver.close()
            logger.info("RAGPipeline Neo4j connection closed")


# ============================================================================
# Singleton
# ============================================================================
_pipeline_instance: Optional[RAGPipeline] = None


def get_rag_pipeline() -> RAGPipeline:
    """Get or create the singleton RAGPipeline instance."""
    global _pipeline_instance
    if _pipeline_instance is None:
        _pipeline_instance = RAGPipeline()
    return _pipeline_instance


def close_rag_pipeline():
    """Close the singleton."""
    global _pipeline_instance
    if _pipeline_instance:
        _pipeline_instance.close()
        _pipeline_instance = None
