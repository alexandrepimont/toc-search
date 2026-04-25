"""
toc_search — geological PDF knowledge-base toolkit.

Public API
----------
    from toc_search import Settings, Neo4jClient, ChunkRepository
    from toc_search import ingest_directory, load_and_split
    from toc_search import answer_question

Quick-start
-----------
    from dotenv import load_dotenv
    from langchain_ollama import ChatOllama
    from toc_search import Settings, Neo4jClient, ChunkRepository, answer_question

    load_dotenv()
    settings = Settings.from_env()
    repo     = ChunkRepository(Neo4jClient(settings))
    llm      = ChatOllama(model=settings.chat_model, base_url=settings.ollama_base_url)

    print(answer_question("What is the TOC of the Akimeugah Formation?", repo, llm))
"""
from .config import Settings
from .db.client import Neo4jClient
from .db.repository import ChunkRepository
from .ingestion.pipeline import ingest_directory, ingest_pdf, load_and_split
from .prompts import GEOCHEM_RE, TOC_LINE, deduplicate, make_doc
from .search.engine import answer_question, stream_answer

__all__ = [
    # Configuration
    "Settings",
    # Database layer
    "Neo4jClient",
    "ChunkRepository",
    # Ingestion
    "load_and_split",
    "ingest_pdf",
    "ingest_directory",
    # Search / QA
    "answer_question",
    "stream_answer",
    # Shared utilities
    "make_doc",
    "deduplicate",
    "TOC_LINE",
    "GEOCHEM_RE",
]
