"""
toc_search/config.py — centralised configuration.

All runtime settings are read from environment variables (or a .env file
loaded by the caller). Defaults are provided for optional values.

Usage
-----
    from toc_search.config import Settings

    settings = Settings.from_env()          # reads current env
    settings = Settings(chat_model="...")   # override individual fields
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def _require(key: str) -> str:
    """Return env var value or raise a clear error."""
    val = os.environ.get(key)
    if not val:
        raise EnvironmentError(
            f"Required environment variable {key!r} is not set. "
            "Copy .env.example → .env and fill in the values."
        )
    return val


def _optional(key: str, default: str) -> str:
    return os.environ.get(key, default)


@dataclass
class Settings:
    # ── Neo4j ────────────────────────────────────────────────────────────
    neo4j_uri: str = field(default_factory=lambda: _require("NEO4J_URI"))
    neo4j_user: str = field(default_factory=lambda: _require("NEO4J_USER"))
    neo4j_password: str = field(default_factory=lambda: _require("NEO4J_PASSWORD"))

    # ── Ollama ───────────────────────────────────────────────────────────
    ollama_base_url: str = field(
        default_factory=lambda: _optional("OLLAMA_BASE_URL", "http://localhost:11434")
    )
    embedding_model: str = field(
        default_factory=lambda: _optional("EMBEDDING_MODEL", "nomic-embed-text")
    )
    chat_model: str = field(
        default_factory=lambda: _optional("CHAT_MODEL", "gemma4:e4b")
    )

    # ── Chunking ─────────────────────────────────────────────────────────
    chunk_size: int = field(
        default_factory=lambda: int(_optional("CHUNK_SIZE", "1000"))
    )
    chunk_overlap: int = field(
        default_factory=lambda: int(_optional("CHUNK_OVERLAP", "200"))
    )

    # ── Vector index ─────────────────────────────────────────────────────
    vector_index_name: str = field(
        default_factory=lambda: _optional("VECTOR_INDEX_NAME", "chunk_embeddings")
    )
    top_k_vector: int = field(
        default_factory=lambda: int(_optional("TOP_K_VECTOR", "10"))
    )

    # ── File system ──────────────────────────────────────────────────────
    assets_dir: Path = field(
        default_factory=lambda: Path(
            _optional("ASSETS_DIR", str(Path(__file__).parent.parent / "assets"))
        )
    )

    @classmethod
    def from_env(cls) -> Settings:
        """Construct Settings by reading the current process environment."""
        return cls()
