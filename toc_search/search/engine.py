"""
toc_search/search/engine.py — answer geological questions from Neo4j context.

The single public function *answer_question* retrieves relevant chunks via
the ChunkRepository (no Cypher here) and passes them to the LLM.

Usage
-----
    from langchain_ollama import ChatOllama
    from toc_search.config import Settings
    from toc_search.db.client import Neo4jClient
    from toc_search.db.repository import ChunkRepository
    from toc_search.search.engine import answer_question

    settings = Settings.from_env()
    repo     = ChunkRepository(Neo4jClient(settings))
    llm      = ChatOllama(
                   model=settings.chat_model,
                   base_url=settings.ollama_base_url,
                   temperature=0,
               )

    reply = answer_question("What is the TOC of the Akimeugah Formation?", repo, llm)
"""
from __future__ import annotations

import re

from langchain_core.documents import Document
from langchain_ollama import ChatOllama

from ..db.repository import ChunkRepository
from ..prompts import GEOCHEM_RE, SYSTEM_PROMPT


# ── internal helpers ─────────────────────────────────────────────────────────

def _fmt_chunks(label: str, docs: list[Document]) -> str:
    """Format a list of documents into a labelled context block."""
    parts: list[str] = []
    for i, doc in enumerate(docs, 1):
        src = doc.metadata.get("document", "unknown")
        pg = doc.metadata.get("page", "?")
        parts.append(f"[{label}{i} | {src} | p.{pg}]\n{doc.page_content}")
    return "\n\n".join(parts)


# ── public API ────────────────────────────────────────────────────────────────

def answer_question(
    question: str,
    repo: ChunkRepository,
    llm: ChatOllama,
    *,
    documents: list[str] | None = None,
    document: str | None = None,
) -> str:
    """
    Answer *question* using context chunks retrieved from *repo*.

    Parameters
    ----------
    question:  Natural-language question from the user.
    repo:      ChunkRepository (the only database dependency).
    llm:       Instantiated ChatOllama (or any compatible LangChain LLM).
    documents: Pre-fetched document list (avoids a round-trip if available).
    document:  When set, scope retrieval to this single document filename.

    Returns
    -------
    The LLM's answer as a plain string.
    """
    if documents is None:
        documents = repo.list_documents()

    clean_question = re.sub(r"[^\w\s]", " ", question.lower())
    is_geochem = bool(GEOCHEM_RE.search(question))
    geochem_terms: list[str] = (
        ["organic carbon", "vitrinite", "source rock", "maturity", "toc", "vro"]
        if is_geochem
        else []
    )

    # Retrieve chunks — scoped to document when provided.
    toc_chunks = (
        repo.find_toc_chunks_for_document(document)
        if document
        else repo.find_toc_chunks()
    )
    geochem_chunks = (
        repo.find_geochem_chunks_for_document(document)
        if document
        else repo.find_geochem_chunks()
    ) if is_geochem else []
    relevant_chunks = repo.find_relevant_chunks(
        clean_question,
        geochem_terms=geochem_terms,
        document=document,
    )

    # Build context string.
    doc_list = chr(10).join(f"  - {d}" for d in documents)
    context = (
        f"DOCUMENTS IN KNOWLEDGE BASE:\n{doc_list}\n\n"
        f"=== TOC CHUNKS (structural table of contents) ===\n\n"
        f"{_fmt_chunks('T', toc_chunks)}\n\n"
    )
    if is_geochem and geochem_chunks:
        context += (
            f"=== GEOCHEMICAL CHUNKS (TOC %, VRo, vitrinite) ===\n\n"
            f"{_fmt_chunks('G', geochem_chunks)}\n\n"
        )
    if relevant_chunks:
        context += (
            f"=== RELEVANT CONTENT CHUNKS ===\n\n"
            f"{_fmt_chunks('C', relevant_chunks)}"
        )

    response = llm.invoke([
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"Question: {question}\n\n{context}"},
    ])
    return response.content


def stream_answer(
    question: str,
    repo: ChunkRepository,
    llm: ChatOllama,
    *,
    documents: list[str] | None = None,
    document: str | None = None,
):
    """
    Streaming variant of *answer_question*.

    Yields text chunks as the LLM produces them so callers can display
    tokens incrementally (e.g. via ``st.write_stream``).
    """
    if documents is None:
        documents = repo.list_documents()

    clean_question = re.sub(r"[^\w\s]", " ", question.lower())
    is_geochem = bool(GEOCHEM_RE.search(question))
    geochem_terms: list[str] = (
        ["organic carbon", "vitrinite", "source rock", "maturity", "toc", "vro"]
        if is_geochem
        else []
    )

    toc_chunks = (
        repo.find_toc_chunks_for_document(document)
        if document
        else repo.find_toc_chunks()
    )
    geochem_chunks = (
        repo.find_geochem_chunks_for_document(document)
        if document
        else repo.find_geochem_chunks()
    ) if is_geochem else []
    relevant_chunks = repo.find_relevant_chunks(
        clean_question,
        geochem_terms=geochem_terms,
        document=document,
    )

    doc_list = chr(10).join(f"  - {d}" for d in documents)
    context = (
        f"DOCUMENTS IN KNOWLEDGE BASE:\n{doc_list}\n\n"
        f"=== TOC CHUNKS (structural table of contents) ===\n\n"
        f"{_fmt_chunks('T', toc_chunks)}\n\n"
    )
    if is_geochem and geochem_chunks:
        context += (
            f"=== GEOCHEMICAL CHUNKS (TOC %, VRo, vitrinite) ===\n\n"
            f"{_fmt_chunks('G', geochem_chunks)}\n\n"
        )
    if relevant_chunks:
        context += (
            f"=== RELEVANT CONTENT CHUNKS ===\n\n"
            f"{_fmt_chunks('C', relevant_chunks)}"
        )

    for chunk in llm.stream([
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"Question: {question}\n\n{context}"},
    ]):
        yield chunk.content
