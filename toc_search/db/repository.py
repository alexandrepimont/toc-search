"""
toc_search/db/repository.py — the ONLY place that contains Cypher queries.

ChunkRepository wraps a Neo4jClient and exposes every database operation
the application needs. No Cypher must appear anywhere else in the codebase.

Usage
-----
    from toc_search.config import Settings
    from toc_search.db.client import Neo4jClient
    from toc_search.db.repository import ChunkRepository

    repo = ChunkRepository(Neo4jClient(Settings.from_env()))
    docs = repo.list_documents()
"""
from __future__ import annotations

from langchain_core.documents import Document

from ..prompts import TOC_LINE, deduplicate, make_doc
from .client import Neo4jClient


class ChunkRepository:
    """Data-access object — all Neo4j reads and writes live here."""

    def __init__(self, client: Neo4jClient) -> None:
        self._client = client

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    # Document listing
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

    def list_documents(self) -> list[str]:
        """Return sorted list of unique document filenames in the index."""
        rows = self._client.graph.query(
            "MATCH (c:Chunk) RETURN DISTINCT c.document AS document ORDER BY document"
        )
        return [r["document"] for r in rows if r.get("document")]

    def get_ingested_documents(self) -> set[str]:
        """Return the set of document filenames already stored."""
        rows = self._client.graph.query(
            "MATCH (c:Chunk) RETURN DISTINCT c.document AS document"
        )
        return {r["document"] for r in rows if r.get("document")}

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    # Storage
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

    def drop_all_chunks(self) -> None:
        """Wipe every Chunk node and the vector index."""
        self._client.graph.query("MATCH (n:Chunk) DETACH DELETE n")
        self._client.graph.query(
            f"DROP INDEX {self._client._settings.vector_index_name} IF EXISTS"
        )
        self._client.invalidate_vector_store()

    def add_documents(self, docs: list[Document]) -> None:
        """
        Add chunks to the vector index, creating it if it does not yet exist.
        """
        try:
            self._client.vector_store.add_documents(docs)
        except Exception:
            # Index does not exist yet — build from scratch.
            self._client.create_vector_store(docs)

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    # TOC retrieval
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

    def find_toc_chunks(self) -> list[Document]:
        """Find structural Table-of-Contents chunks across all documents."""
        top_k = self._client._settings.top_k_vector

        kw_rows = self._client.graph.query(
            """
            MATCH (c:Chunk)
            WHERE toLower(c.text) CONTAINS 'table of contents'
               OR toLower(c.text) CONTAINS 'contents'
            RETURN c.text AS text, c.document AS document, c.page AS page
            """
        )
        chunks: list[Document] = [make_doc(r) for r in kw_rows]

        vec_chunks = self._client.vector_store.similarity_search(
            "table of contents list of sections chapters headings page numbers",
            k=top_k,
        )
        chunks.extend(vec_chunks)

        all_chunks = deduplicate(chunks)
        toc_like = [c for c in all_chunks if TOC_LINE.search(c.page_content)]
        return toc_like if toc_like else all_chunks

    def find_toc_chunks_for_document(self, document: str) -> list[Document]:
        """Find TOC-like chunks scoped to a single document."""
        kw_rows = self._client.graph.query(
            """
            MATCH (c:Chunk)
            WHERE c.document = $doc
              AND (
                toLower(c.text) CONTAINS 'table of contents'
                OR toLower(c.text) CONTAINS 'contents'
                OR c.text =~ '(?s).*\\d+[\\.]\\d*\\s+\\w.*'
              )
            RETURN c.text AS text, c.document AS document, c.page AS page
            """,
            params={"doc": document},
        )
        chunks: list[Document] = [make_doc(r) for r in kw_rows]

        vec_chunks = self._client.vector_store.similarity_search(
            f"table of contents sections chapters headings page numbers {document}",
            k=self._client._settings.top_k_vector,
        )
        doc_vec = [c for c in vec_chunks if c.metadata.get("document") == document]
        chunks.extend(doc_vec)

        all_chunks = deduplicate(chunks)
        toc_like = [c for c in all_chunks if TOC_LINE.search(c.page_content)]
        return toc_like if toc_like else all_chunks

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    # Geochemical retrieval
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

    _GEOCHEM_WHERE = """\
            toLower(c.text) CONTAINS 'total organic carbon'
               OR toLower(c.text) CONTAINS 'organic carbon'
               OR toLower(c.text) CONTAINS 'vitrinite'
               OR toLower(c.text) CONTAINS 'reflectance'
               OR toLower(c.text) CONTAINS 'source rock'
               OR toLower(c.text) CONTAINS 'maturity'
               OR toLower(c.text) CONTAINS '%ro'
               OR toLower(c.text) CONTAINS ' toc '
               OR toLower(c.text) CONTAINS '(toc)'
               OR toLower(c.text) CONTAINS 'toc:'
               OR toLower(c.text) CONTAINS ' vro'
               OR toLower(c.text) CONTAINS 'vro '\
    """

    def find_geochem_chunks(self) -> list[Document]:
        """Find geochemical data chunks across all documents."""
        top_k = self._client._settings.top_k_vector

        rows = self._client.graph.query(
            f"""
            MATCH (c:Chunk)
            WHERE {self._GEOCHEM_WHERE}
            RETURN c.text AS text, c.document AS document, c.page AS page
            ORDER BY c.document, toInteger(c.page)
            """
        )
        keyword_chunks = [make_doc(r) for r in rows]

        vec_chunks = self._client.vector_store.similarity_search(
            "total organic carbon TOC percent vitrinite reflectance VRo maturity "
            "source rock geochemistry",
            k=top_k,
        )
        return deduplicate(keyword_chunks + vec_chunks)

    def find_geochem_chunks_for_document(self, document: str) -> list[Document]:
        """Find geochemical data chunks scoped to a single document."""
        rows = self._client.graph.query(
            f"""
            MATCH (c:Chunk)
            WHERE c.document = $doc
              AND (
                {self._GEOCHEM_WHERE}
              )
            RETURN c.text AS text, c.document AS document, c.page AS page
            ORDER BY toInteger(c.page)
            """,
            params={"doc": document},
        )
        return deduplicate([make_doc(r) for r in rows])

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    # Formation / keyword retrieval
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

    def find_formation_chunks(self, formation: str) -> list[Document]:
        """Return every chunk that mentions *formation* (case-insensitive)."""
        rows = self._client.graph.query(
            """
            MATCH (c:Chunk)
            WHERE toLower(c.text) CONTAINS toLower($formation)
            RETURN c.text AS text, c.document AS document, c.page AS page
            ORDER BY c.document, toInteger(c.page)
            """,
            params={"formation": formation},
        )
        return [make_doc(r) for r in rows]

    def find_relevant_chunks(
        self,
        question_lower: str,
        geochem_terms: list[str] | None = None,
        document: str | None = None,
        limit: int = 30,
    ) -> list[Document]:
        """
        Find chunks relevant to *question_lower*, optionally scoped to one
        *document* and boosted by *geochem_terms*.
        """
        doc_filter = "c.document = $doc AND " if document else ""
        rows = self._client.graph.query(
            f"""
            MATCH (c:Chunk)
            WHERE {doc_filter}(
                any(word IN split($q, ' ')
                    WHERE size(word) > 2
                      AND toLower(c.text) CONTAINS word)
                OR any(term IN $terms
                    WHERE toLower(c.text) CONTAINS term)
            )
            RETURN c.text AS text, c.document AS document, c.page AS page
            ORDER BY c.document, toInteger(c.page)
            LIMIT $limit
            """,
            params={
                "doc": document,
                "q": question_lower,
                "terms": geochem_terms or [],
                "limit": limit,
            },
        )
        return [make_doc(r) for r in rows]
