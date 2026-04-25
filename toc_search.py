"""
toc_search.py — backward-compatibility shim.

This file is superseded by the toc_search/ package. Python's import system
will prefer the package directory over this file, so this module is only
executed when run directly:

    uv run toc_search.py
    uv run toc_search.py "What is the TOC of the Akimeugah Formation?"

For the proper entry points see:
    uv run -m toc_search.cli.chat
    toc-chat    (after pip install -e .)
"""
from toc_search.cli.chat import main

if __name__ == "__main__":
    main()

    uv run toc_search.py
    > What TOC can I find in this article?
    > Which sections cover the Akimeugah Basin?

    # Single question — answer and exit
    uv run toc_search.py "retrieve TOC for all formations in this article"
"""

import os
import re
import sys

from dotenv import load_dotenv
from langchain_core.documents import Document
from langchain_neo4j import Neo4jGraph, Neo4jVector
from langchain_ollama import ChatOllama, OllamaEmbeddings

load_dotenv()

NEO4J_URI = os.environ["NEO4J_URI"]
NEO4J_USER = os.environ["NEO4J_USER"]
NEO4J_PASSWORD = os.environ["NEO4J_PASSWORD"]

EMBEDDING_MODEL = "nomic-embed-text"
CHAT_MODEL = "llama3:8b"         # change to any model you have pulled in Ollama
OLLAMA_BASE_URL = "http://localhost:11434"

TOP_K_VECTOR = 10

# Matches numbered/lettered TOC lines and dot-leader entries anywhere in a chunk
_TOC_LINE = re.compile(
    r"(table\s+of\s+contents"
    r"|^\s*\d+[\.\d]*\s+\w"           # numbered heading: "1.2 Introduction"
    r"|^[A-Z][^a-z\n]{2,}\s*\n"       # ALL-CAPS heading line
    r"|\w[\w\s,]+\.{3,}\s*\d+"        # dot-leader entry: "Introduction ..... 5"
    r"|\w[\w\s,]+\s{2,}\d+$)",        # spaced page ref: "Introduction    5"
    re.IGNORECASE | re.MULTILINE,
)

# Detects geochemical questions about TOC (Total Organic Carbon) / VRo
_GEOCHEM_RE = re.compile(
    r"total\s+organic\s+carbon|\btoc\b|vitrinite|\bvro?\b|source\s+rock|geochemi",
    re.IGNORECASE,
)

SYSTEM_PROMPT = """\
You are a geological document analyst with access to ingested PDF articles stored in a \
knowledge base. You answer questions about Total Organic Carbon (TOC values), Vitrinite \
reflectance (VRo/Vro), structural Table of Contents (section headings), and geological \
formations found in those articles.

════════════════════════════════════════
DOMAIN KNOWLEDGE — use this when interpreting geochemical data
════════════════════════════════════════

VRo / Vro (Vitrinite Reflectance, %Ro)
───────────────────────────────────────
Vitrinite Reflectance (%Ro) is a quantitative measure of thermal maturity based on how
much light vitrinite reflects under a microscope. VRo and Vro mean exactly the same thing;
the difference is purely stylistic (capitalization varies by lab or publication).
It is normally reported as mean random vitrinite reflectance (%Ro).

Thermal maturity thresholds (approximate):
  %Ro < 0.5   → Immature (no significant hydrocarbon generation)
  %Ro 0.5–0.7 → Early oil window
  %Ro 0.7–1.0 → Peak oil window
  %Ro 1.0–1.3 → Late oil / condensate window
  %Ro 1.3–2.0 → Wet gas / condensate window
  %Ro > 2.0   → Dry gas / over-mature

TOC (Total Organic Carbon)
──────────────────────────
TOC is the weight percent of organic carbon in a rock (wt% TOC). It measures the
QUANTITY of organic matter, not maturity or hydrocarbon type.

Source rock richness guidelines:
  TOC < 0.5 %   → Poor
  TOC 0.5–1.0 % → Fair
  TOC 1.0–2.0 % → Good
  TOC 2.0–4.0 % → Very good
  TOC > 4.0 %   → Excellent

════════════════════════════════════════

You will be given:
- DOCUMENTS: the list of PDF filenames available.
- TOC CHUNKS: raw text passages containing structural section headings.
- GEOCHEMICAL CHUNKS: raw text passages containing TOC %, VRo values, or related data,
  tagged with source document and page number.
- RELEVANT CONTENT CHUNKS: other passages relevant to the question.

Rules:
- ONLY use values and names that appear verbatim in the provided chunks.
- DO NOT fabricate values, formation names, page numbers, or section titles.
- When reporting VRo or TOC values, interpret them using the domain knowledge above
  (e.g. state whether the rock is immature, in the oil window, etc.).
- Always report the geological formation the data belongs to.
- Always include the source document path and page number for every finding.
- If information is not present in the chunks, say so explicitly.

For structural Table of Contents questions, output per document:
  Document: <filename>
  ─────────────────────────────
  1. <Section Title>
     1.1 <Subsection>
  2. <Section Title>
  ─────────────────────────────

For geochemical data questions (TOC %, VRo, vitrinite reflectance), output per finding:
  Formation: <geological formation name>
  Document:  <article filename>  |  Page: <page number>
  TOC:       <value(s) if present, e.g. "2.3 wt%">  →  <richness interpretation>
  VRo:       <value(s) if present, e.g. "0.8 %Ro">  →  <maturity interpretation>
  Notes:     <any additional geochemical context from the chunk>

For formation location questions, output:
  Formation: <name> — <Document filename>
  Covered by: <Section title(s)>
  Pages: <page list>
"""


def _make_doc(row: dict) -> Document:
    return Document(
        page_content=row["text"],
        metadata={
            "document": row.get("document", "unknown"),
            "page": row.get("page", "?"),
        },
    )


def _deduplicate(docs: list) -> list:
    seen: set = set()
    result = []
    for doc in docs:
        key = doc.page_content[:120]
        if key not in seen:
            seen.add(key)
            result.append(doc)
    return result


def find_formation_chunks(formation: str, graph: Neo4jGraph) -> list:
    """Find every chunk that directly mentions the formation — across all pages."""
    rows = graph.query(
        """
        MATCH (c:Chunk)
        WHERE toLower(c.text) CONTAINS toLower($formation)
        RETURN c.text AS text,
               c.document AS document,
               c.page AS page
        ORDER BY c.document, toInteger(c.page)
        """,
        params={"formation": formation},
    )
    return [_make_doc(r) for r in rows]


def list_documents(graph: Neo4jGraph) -> list[str]:
    """Return all unique document filenames stored in Neo4j."""
    rows = graph.query(
        "MATCH (c:Chunk) RETURN DISTINCT c.document AS document ORDER BY document"
    )
    return [r["document"] for r in rows if r.get("document")]


def find_toc_chunks(graph: Neo4jGraph, vector_store: Neo4jVector) -> list:
    """Find TOC chunks anywhere in the document — no page-number assumptions."""
    chunks: list = []

    kw_rows = graph.query(
        """
        MATCH (c:Chunk)
        WHERE toLower(c.text) CONTAINS 'table of contents'
           OR toLower(c.text) CONTAINS 'contents'
        RETURN c.text AS text,
               c.document AS document,
               c.page AS page
        """
    )
    chunks.extend(_make_doc(r) for r in kw_rows)

    vec_chunks = vector_store.similarity_search(
        "table of contents list of sections chapters headings page numbers", k=TOP_K_VECTOR
    )
    chunks.extend(vec_chunks)

    all_chunks = _deduplicate(chunks)
    toc_like = [c for c in all_chunks if _TOC_LINE.search(c.page_content)]
    return toc_like if toc_like else all_chunks


def find_geochem_chunks(graph: Neo4jGraph, vector_store: Neo4jVector) -> list:
    """Find chunks containing Total Organic Carbon, VRo, or vitrinite reflectance data."""
    rows = graph.query(
        """
        MATCH (c:Chunk)
        WHERE toLower(c.text) CONTAINS 'total organic carbon'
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
           OR toLower(c.text) CONTAINS 'vro '
        RETURN c.text AS text,
               c.document AS document,
               c.page AS page
        ORDER BY c.document, toInteger(c.page)
        """
    )
    keyword_chunks = [_make_doc(r) for r in rows]

    vec_chunks = vector_store.similarity_search(
        "total organic carbon TOC percent vitrinite reflectance VRo maturity source rock geochemistry",
        k=TOP_K_VECTOR,
    )

    return _deduplicate(keyword_chunks + vec_chunks)


def answer_question(
    question: str,
    documents: list[str],
    toc_chunks: list,
    geochem_chunks: list,
    graph: Neo4jGraph,
    llm: ChatOllama,
) -> str:
    """Build context from Neo4j and ask the LLM to answer the user's question."""

    def _fmt(label: str, docs: list) -> str:
        parts = []
        for i, doc in enumerate(docs, 1):
            src = doc.metadata.get("document", "unknown")
            pg = doc.metadata.get("page", "?")
            parts.append(f"[{label}{i} | {src} | p.{pg}]\n{doc.page_content}")
        return "\n\n".join(parts)

    # Strip punctuation from question words; use min length 3 to catch TOC/VRo
    # When the question is geochemical, also force-search geochem terms directly.
    clean_question = re.sub(r"[^\w\s]", " ", question.lower())
    geochem_terms = (
        ["organic carbon", "vitrinite", "source rock", "maturity", "TOC", "VRo", "Vro"]
        if _GEOCHEM_RE.search(question)
        else []
    )
    formation_rows = graph.query(
        """
        MATCH (c:Chunk)
        WHERE any(word IN split($q, ' ')
              WHERE size(word) > 2 AND toLower(c.text) CONTAINS word)
           OR any(term IN $terms WHERE toLower(c.text) CONTAINS term)
        RETURN c.text AS text,
               c.document AS document,
               c.page AS page
        ORDER BY c.document, toInteger(c.page)
        LIMIT 30
        """,
        params={"q": clean_question, "terms": geochem_terms},
    )
    relevant_chunks = [_make_doc(r) for r in formation_rows]

    context = (
        f"DOCUMENTS IN KNOWLEDGE BASE:\n{chr(10).join(f'  - {d}' for d in documents)}\n\n"
        f"=== TOC CHUNKS (structural table of contents) ===\n\n{_fmt('T', toc_chunks)}\n\n"
    )

    # Include geochemical chunks when the question is about TOC % / VRo / vitrinite
    if _GEOCHEM_RE.search(question) and geochem_chunks:
        context += f"=== GEOCHEMICAL CHUNKS (TOC %, VRo, vitrinite) ===\n\n{_fmt('G', geochem_chunks)}\n\n"

    if relevant_chunks:
        context += f"=== RELEVANT CONTENT CHUNKS ===\n\n{_fmt('C', relevant_chunks)}"

    response = llm.invoke([
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"Question: {question}\n\n{context}"},
    ])
    return response.content


def main() -> None:
    graph = Neo4jGraph(url=NEO4J_URI, username=NEO4J_USER, password=NEO4J_PASSWORD)
    embeddings = OllamaEmbeddings(model=EMBEDDING_MODEL, base_url=OLLAMA_BASE_URL)
    vector_store = Neo4jVector.from_existing_index(
        embeddings,
        url=NEO4J_URI,
        username=NEO4J_USER,
        password=NEO4J_PASSWORD,
        index_name="chunk_embeddings",
        node_label="Chunk",
        text_node_property="text",
        embedding_node_property="embedding",
    )
    llm = ChatOllama(model=CHAT_MODEL, base_url=OLLAMA_BASE_URL, temperature=0)

    print("Loading knowledge base...")
    documents = list_documents(graph)
    toc_chunks = find_toc_chunks(graph, vector_store)
    geochem_chunks = find_geochem_chunks(graph, vector_store)
    print(
        f"Ready. {len(documents)} document(s), "
        f"{len(toc_chunks)} structural TOC chunk(s), "
        f"{len(geochem_chunks)} geochemical chunk(s) indexed.\n"
    )

    # If a question was passed as a CLI argument, answer it and exit.
    if len(sys.argv) > 1:
        question = " ".join(sys.argv[1:])
        print(f"> {question}\n")
        print(answer_question(question, documents, toc_chunks, geochem_chunks, graph, llm))
        return

    print("Ask a question about the articles (Ctrl+C to quit).\n")

    while True:
        try:
            question = input("> ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nBye.")
            break
        if not question:
            continue
        answer = answer_question(question, documents, toc_chunks, geochem_chunks, graph, llm)
        print(f"\n{answer}\n")


if __name__ == "__main__":
    main()