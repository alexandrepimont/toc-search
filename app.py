"""
app.py - Streamlit UI for querying geological PDF articles stored in Neo4j.

Usage:
    uv run streamlit run app.py
"""

import os
import re

from document_processor import ASSETS_DIR, add_to_neo4j, get_ingested_documents, load_and_split
import streamlit as st
from dotenv import load_dotenv
from langchain_neo4j import Neo4jGraph, Neo4jVector
from langchain_ollama import ChatOllama, OllamaEmbeddings

from toc_search import (
    CHAT_MODEL,
    EMBEDDING_MODEL,
    OLLAMA_BASE_URL,
    SYSTEM_PROMPT,
    _GEOCHEM_RE,
    _deduplicate,
    _make_doc,
    answer_question,
    find_geochem_chunks,
    find_toc_chunks,
    list_documents,
)

load_dotenv()

NEO4J_URI = os.environ["NEO4J_URI"]
NEO4J_USER = os.environ["NEO4J_USER"]
NEO4J_PASSWORD = os.environ["NEO4J_PASSWORD"]


# ---------------------------------------------------------------------------
# Cached resources — initialised once per Streamlit session
# ---------------------------------------------------------------------------

@st.cache_resource(show_spinner="Connecting to Neo4j & Ollama...")
def load_resources():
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
    return graph, vector_store, llm


@st.cache_data(show_spinner="Loading documents...")
def load_documents():
    graph, _, _ = load_resources()
    return list_documents(graph)


@st.cache_data(show_spinner="Indexing geochemical chunks...", ttl=300)
def load_geochem_chunks_for(document: str):
    graph, _, _ = load_resources()
    rows = graph.query(
        """
        MATCH (c:Chunk)
        WHERE c.document = $doc
          AND (
            toLower(c.text) CONTAINS 'total organic carbon'
            OR toLower(c.text) CONTAINS 'organic carbon'
            OR toLower(c.text) CONTAINS 'vitrinite'
            OR toLower(c.text) CONTAINS 'reflectance'
            OR toLower(c.text) CONTAINS 'maturity'
            OR toLower(c.text) CONTAINS '%ro'
            OR toLower(c.text) CONTAINS ' toc '
            OR toLower(c.text) CONTAINS '(toc)'
            OR toLower(c.text) CONTAINS 'toc:'
            OR toLower(c.text) CONTAINS ' vro'
            OR toLower(c.text) CONTAINS 'vro '
          )
        RETURN c.text AS text, c.document AS document, c.page AS page
        ORDER BY toInteger(c.page)
        """,
        params={"doc": document},
    )
    return _deduplicate([_make_doc(r) for r in rows])


@st.cache_data(show_spinner="Indexing structural TOC...", ttl=300)
def load_toc_chunks_for(document: str):
    graph, _, _ = load_resources()
    rows = graph.query(
        """
        MATCH (c:Chunk)
        WHERE c.document = $doc
          AND (
            toLower(c.text) CONTAINS ' toc'
          )
        RETURN c.text AS text, c.document AS document, c.page AS page
        """,
        params={"doc": document},
    )
    return _deduplicate([_make_doc(r) for r in rows])


def answer_for_document(question: str, document: str) -> str:
    """Answer a question scoped to a single document."""
    graph, _, llm = load_resources()
    toc_chunks = load_toc_chunks_for(document)
    geochem_chunks = load_geochem_chunks_for(document)

    clean_question = re.sub(r"[^\w\s]", " ", question.lower())
    geochem_terms = (
        ["organic carbon", "vitrinite", "maturity", "toc", "vro"]
        if _GEOCHEM_RE.search(question)
        else []
    )
    rows = graph.query(
        """
        MATCH (c:Chunk)
        WHERE c.document = $doc
          AND (
            any(word IN split($q, ' ') WHERE size(word) > 2 AND toLower(c.text) CONTAINS word)
            OR any(term IN $terms WHERE toLower(c.text) CONTAINS term)
          )
        RETURN c.text AS text, c.document AS document, c.page AS page
        ORDER BY toInteger(c.page)
        LIMIT 30
        """,
        params={"doc": document, "q": clean_question, "terms": geochem_terms},
    )
    relevant_chunks = [_make_doc(r) for r in rows]

    def _fmt(label, docs):
        parts = []
        for i, doc in enumerate(docs, 1):
            src = doc.metadata.get("document", "unknown")
            pg = doc.metadata.get("page", "?")
            parts.append(f"[{label}{i} | {src} | p.{pg}]\n{doc.page_content}")
        return "\n\n".join(parts)

    context = (
        f"DOCUMENTS IN KNOWLEDGE BASE:\n  - {document}\n\n"
        f"=== TOC CHUNKS (structural table of contents) ===\n\n{_fmt('T', toc_chunks)}\n\n"
    )
    if _GEOCHEM_RE.search(question) and geochem_chunks:
        context += f"=== GEOCHEMICAL CHUNKS (TOC %, VRo, vitrinite) ===\n\n{_fmt('G', geochem_chunks)}\n\n"
    if relevant_chunks:
        context += f"=== RELEVANT CONTENT CHUNKS ===\n\n{_fmt('C', relevant_chunks)}"

    response = llm.invoke([
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"Question: {question}\n\n{context}"},
    ])
    return response.content


# ---------------------------------------------------------------------------
# Layout
# ---------------------------------------------------------------------------

st.set_page_config(
    page_title="Geological PDF Explorer",
    page_icon="🪨",
    layout="wide",
)

st.title("Geological PDF Explorer")

# Sidebar — document selector
with st.sidebar:
    st.header("Select article")
    documents = load_documents()
    if not documents:
        st.warning("No documents found in Neo4j. Upload a PDF below or run `uv run main.py`.")

    selected_doc = st.selectbox("Article", documents, index=0) if documents else None

    st.divider()
    st.caption(f"**Model:** {CHAT_MODEL}")
    st.caption(f"**Embeddings:** {EMBEDDING_MODEL}")

    if st.button("Clear chat", use_container_width=True):
        st.session_state.messages = []
        st.rerun()

    # ------------------------------------------------------------------
    # Drag-and-drop PDF upload
    # ------------------------------------------------------------------
    st.divider()
    st.subheader("Upload articles")
    uploaded_files = st.file_uploader(
        "Drop PDF(s) here or click to browse",
        type=["pdf"],
        accept_multiple_files=True,
        label_visibility="collapsed",
    )
    if uploaded_files:
        already = get_ingested_documents(NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD)
        new_files = [f for f in uploaded_files if f.name not in already]
        skipped = [f.name for f in uploaded_files if f.name in already]
        if skipped:
            st.info(f"Already ingested: {', '.join(skipped)}")
        if new_files:
            progress = st.progress(0, text="Ingesting…")
            for i, uploaded_file in enumerate(new_files):
                dest = ASSETS_DIR / uploaded_file.name
                dest.write_bytes(uploaded_file.getvalue())
                docs = load_and_split(dest)
                add_to_neo4j(NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD, docs)
                progress.progress((i + 1) / len(new_files), text=f"Ingested {uploaded_file.name}")
            st.success(f"Ingested {len(new_files)} new PDF(s).")
            load_documents.clear()
            st.rerun()

# Initialise chat history
if "messages" not in st.session_state:
    st.session_state.messages = []

# Two-column layout: chat (left) | geochemical chunks panel (right)
chat_col, geochem_col = st.columns([3, 2], gap="large")

with chat_col:
    st.subheader(f"Chat — {selected_doc}", divider="gray")

    # Render existing chat messages
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    # Input
    if prompt := st.chat_input("Ask a question about this article…"):
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        with st.chat_message("assistant"):
            with st.spinner("Thinking…"):
                answer = answer_for_document(prompt, selected_doc)
            st.markdown(answer)

        st.session_state.messages.append({"role": "assistant", "content": answer})

with geochem_col:
    st.subheader("Geochemical chunks", divider="orange")
    geochem_chunks = load_geochem_chunks_for(selected_doc)

    if not geochem_chunks:
        st.info("No geochemical data found for this article.")
    else:
        st.caption(f"{len(geochem_chunks)} chunk(s) containing TOC %, VRo, or vitrinite data")
        for chunk in geochem_chunks:
            pg = chunk.metadata.get("page", "?")
            with st.expander(f"Page {pg}", expanded=False):
                # Highlight key terms in the chunk text
                text = chunk.page_content
                for term in [
                    "Total Organic Carbon", "total organic carbon",
                    "vitrinite", "Vitrinite",
                    "reflectance", "Reflectance",
                    "VRo", "Vro", "vro", "%Ro",
                ]:
                    text = text.replace(term, f"**{term}**")
                st.markdown(text)
