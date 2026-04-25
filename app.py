"""
app.py — Streamlit UI for querying geological PDF articles stored in Neo4j.

Usage:
    uv run streamlit run app.py
"""

from pathlib import Path

import streamlit as st
from dotenv import load_dotenv
from langchain_ollama import ChatOllama

from toc_search import (
    ChunkRepository,
    Neo4jClient,
    Settings,
    answer_question,
    ingest_directory,
    ingest_pdf,
    stream_answer,
)

load_dotenv()

# ---------------------------------------------------------------------------
# Cached resources — initialised once per Streamlit session
# ---------------------------------------------------------------------------

@st.cache_resource(show_spinner="Connecting to Neo4j & Ollama…")
def _load_resources():
    settings = Settings.from_env()
    client = Neo4jClient(settings)
    repo = ChunkRepository(client)
    llm = ChatOllama(
        model=settings.chat_model,
        base_url=settings.ollama_base_url,
        temperature=0,
    )
    return settings, repo, llm


@st.cache_data(show_spinner="Loading documents…")
def _get_documents() -> list[str]:
    _, repo, _ = _load_resources()
    return repo.list_documents()


@st.cache_data(show_spinner="Indexing geochemical chunks…", ttl=300)
def _get_geochem_chunks(document: str):
    _, repo, _ = _load_resources()
    return repo.find_geochem_chunks_for_document(document)


def _answer_for_document(question: str, document: str) -> str:
    settings, repo, llm = _load_resources()
    return answer_question(question, repo, llm, document=document)


def _stream_for_document(question: str, document: str):
    settings, repo, llm = _load_resources()
    return stream_answer(question, repo, llm, document=document)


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
    documents = _get_documents()
    if not documents:
        st.warning("No documents found in Neo4j. Upload a PDF below or run `toc-ingest`.")

    selected_doc = st.selectbox("Article", documents, index=0) if documents else None

    settings, _, _ = _load_resources()
    st.divider()
    st.caption(f"**Model:** {settings.chat_model}")
    st.caption(f"**Embeddings:** {settings.embedding_model}")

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
        settings, repo, _ = _load_resources()
        already = repo.get_ingested_documents()
        new_files = [f for f in uploaded_files if f.name not in already]
        skipped = [f.name for f in uploaded_files if f.name in already]
        if skipped:
            st.info(f"Already ingested: {', '.join(skipped)}")
        if new_files:
            progress = st.progress(0, text="Ingesting…")
            for i, uploaded_file in enumerate(new_files):
                dest = settings.assets_dir / uploaded_file.name
                dest.write_bytes(uploaded_file.getvalue())
                ingest_pdf(dest, repo, settings)
                progress.progress(
                    (i + 1) / len(new_files),
                    text=f"Ingested {uploaded_file.name}",
                )
            st.success(f"Ingested {len(new_files)} new PDF(s).")
            _get_documents.clear()
            st.rerun()

    # ------------------------------------------------------------------
    # Run document_processor.py
    # ------------------------------------------------------------------
    st.divider()
    st.subheader("Process assets folder")
    st.caption("Drops all existing chunks and re-ingests every PDF in the assets directory.")
    if st.button("Run document processor", use_container_width=True):
        _settings, _repo, _ = _load_resources()
        with st.spinner("Dropping existing chunks…"):
            _repo.drop_all_chunks()
        pdfs = sorted(_settings.assets_dir.glob("*.pdf"))
        if not pdfs:
            st.warning(f"No PDFs found in {_settings.assets_dir}.")
        else:
            progress = st.progress(0, text="Ingesting…")
            for i, pdf_path in enumerate(pdfs):
                with st.spinner(f"Ingesting {pdf_path.name}…"):
                    ingest_pdf(pdf_path, _repo, _settings)
                progress.progress(
                    (i + 1) / len(pdfs),
                    text=f"Ingested {pdf_path.name}",
                )
            st.success(f"Re-ingested {len(pdfs)} PDF(s).")
        _get_documents.clear()
        _get_geochem_chunks.clear()

    # ------------------------------------------------------------------
    # Erase PDFs
    # ------------------------------------------------------------------
    st.divider()
    st.subheader("Erase PDFs")
    st.caption("Deletes all PDF files from the assets directory and drops their chunks from Neo4j.")
    if st.button("Erase all PDFs", use_container_width=True, type="primary"):
        _settings, _repo, _ = _load_resources()
        pdfs = sorted(_settings.assets_dir.glob("*.pdf"))
        if not pdfs:
            st.warning("No PDFs found in assets directory.")
        else:
            with st.spinner("Dropping chunks from Neo4j…"):
                _repo.drop_all_chunks()
            for pdf_path in pdfs:
                pdf_path.unlink()
            st.success(f"Deleted {len(pdfs)} PDF(s) and cleared the index.")
            _get_documents.clear()
            _get_geochem_chunks.clear()
            st.rerun()

# Initialise chat history
if "messages" not in st.session_state:
    st.session_state.messages = []

# Two-column layout: chat (left) | geochemical chunks panel (right)
chat_col, geochem_col = st.columns([3, 2], gap="large")

with chat_col:
    st.subheader(f"Chat — {selected_doc}", divider="gray")

    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    if prompt := st.chat_input("Ask a question about this article…"):
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        with st.chat_message("assistant"):
            answer = st.write_stream(_stream_for_document(prompt, selected_doc))

        st.session_state.messages.append({"role": "assistant", "content": answer})

with geochem_col:
    st.subheader("Geochemical chunks", divider="orange")
    geochem_chunks = _get_geochem_chunks(selected_doc) if selected_doc else []

    if not geochem_chunks:
        st.info("No geochemical data found for this article.")
    else:
        st.caption(f"{len(geochem_chunks)} chunk(s) containing TOC %, VRo, or vitrinite data")
        for chunk in geochem_chunks:
            pg = chunk.metadata.get("page", "?")
            with st.expander(f"Page {pg}", expanded=False):
                text = chunk.page_content
                for term in [
                    "Total Organic Carbon", "total organic carbon",
                    "vitrinite", "Vitrinite",
                    "reflectance", "Reflectance",
                    "VRo", "Vro", "vro", "%Ro",
                ]:
                    text = text.replace(term, f"**{term}**")
                st.markdown(text)
