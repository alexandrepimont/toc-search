"""
toc_search/db/client.py — lazy-initialising Neo4j + Ollama connections.

All code that needs a database handle receives a *Neo4jClient* instance.
Nothing else in the package ever imports langchain_neo4j directly.

Usage
-----
    from toc_search.config import Settings
    from toc_search.db.client import Neo4jClient

    client = Neo4jClient(Settings.from_env())
    rows   = client.graph.query("MATCH (n:Chunk) RETURN count(n)")
"""
from __future__ import annotations

from langchain_neo4j import Neo4jGraph, Neo4jVector
from langchain_ollama import OllamaEmbeddings

from ..config import Settings


class Neo4jClient:
    """
    Thin wrapper around the three LangChain Neo4j objects.

    All three are initialised lazily on first access so that importing
    the module does not trigger a network connection.
    """

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._graph: Neo4jGraph | None = None
        self._embeddings: OllamaEmbeddings | None = None
        self._vector_store: Neo4jVector | None = None

    # ── graph ────────────────────────────────────────────────────────────────

    @property
    def graph(self) -> Neo4jGraph:
        if self._graph is None:
            self._graph = Neo4jGraph(
                url=self._settings.neo4j_uri,
                username=self._settings.neo4j_user,
                password=self._settings.neo4j_password,
            )
        return self._graph

    # ── embeddings ───────────────────────────────────────────────────────────

    @property
    def embeddings(self) -> OllamaEmbeddings:
        if self._embeddings is None:
            self._embeddings = OllamaEmbeddings(
                model=self._settings.embedding_model,
                base_url=self._settings.ollama_base_url,
            )
        return self._embeddings

    # ── vector store ─────────────────────────────────────────────────────────

    @property
    def vector_store(self) -> Neo4jVector:
        """Connect to an *existing* vector index."""
        if self._vector_store is None:
            self._vector_store = Neo4jVector.from_existing_index(
                self.embeddings,
                url=self._settings.neo4j_uri,
                username=self._settings.neo4j_user,
                password=self._settings.neo4j_password,
                index_name=self._settings.vector_index_name,
                node_label="Chunk",
                text_node_property="text",
                embedding_node_property="embedding",
            )
        return self._vector_store

    def create_vector_store(self, docs: list) -> Neo4jVector:
        """
        Create the vector index from scratch and cache it.

        Called by ChunkRepository.add_documents when the index does not
        exist yet.
        """
        vs = Neo4jVector.from_documents(
            docs,
            self.embeddings,
            url=self._settings.neo4j_uri,
            username=self._settings.neo4j_user,
            password=self._settings.neo4j_password,
            index_name=self._settings.vector_index_name,
            node_label="Chunk",
            text_node_property="text",
            embedding_node_property="embedding",
        )
        self._vector_store = vs
        return vs

    def invalidate_vector_store(self) -> None:
        """Force the next .vector_store access to reconnect."""
        self._vector_store = None
