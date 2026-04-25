"""
toc_search/ingestion/pipeline.py — PDF loading, splitting, and storage.

Three public functions:

* load_and_split   — pure function; no network calls.
* ingest_pdf       — load one PDF and push to the repository.
* ingest_directory — ingest every new PDF in a directory.

Usage
-----
    from pathlib import Path
    from toc_search.config import Settings
    from toc_search.db.client import Neo4jClient
    from toc_search.db.repository import ChunkRepository
    from toc_search.ingestion.pipeline import ingest_directory

    settings = Settings.from_env()
    repo     = ChunkRepository(Neo4jClient(settings))
    ingested = ingest_directory(settings.assets_dir, repo, settings)
"""
from __future__ import annotations

from pathlib import Path

from langchain_community.document_loaders import PyMuPDFLoader
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from ..config import Settings
from ..db.repository import ChunkRepository


def load_and_split(pdf_path: Path, settings: Settings) -> list[Document]:
    """
    Load *pdf_path* with PyMuPDF and split into overlapping chunks.

    This is a pure function: it makes no network calls and can be used
    independently of any database layer.
    """
    loader = PyMuPDFLoader(str(pdf_path))
    raw_docs = loader.load()

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
    )
    chunks = splitter.split_documents(raw_docs)

    for chunk in chunks:
        chunk.metadata["document"] = pdf_path.name

    return chunks


def ingest_pdf(
    pdf_path: Path,
    repo: ChunkRepository,
    settings: Settings,
) -> int:
    """
    Ingest a single PDF into the repository.

    Returns the number of chunks stored.
    """
    docs = load_and_split(pdf_path, settings)
    repo.add_documents(docs)
    return len(docs)


def ingest_directory(
    directory: Path,
    repo: ChunkRepository,
    settings: Settings,
    *,
    skip_existing: bool = True,
) -> list[str]:
    """
    Ingest every PDF in *directory* that is not already in the repository.

    Parameters
    ----------
    directory:      Path to a folder containing *.pdf files.
    repo:           ChunkRepository to write into.
    settings:       Settings (chunk size / overlap come from here).
    skip_existing:  When True (default), skip files already in the index.

    Returns
    -------
    List of filenames that were ingested in this call.
    """
    already_ingested = repo.get_ingested_documents() if skip_existing else set()
    new_pdfs = [
        p for p in sorted(directory.glob("*.pdf"))
        if p.name not in already_ingested
    ]

    ingested: list[str] = []
    for pdf_path in new_pdfs:
        ingest_pdf(pdf_path, repo, settings)
        ingested.append(pdf_path.name)

    return ingested
