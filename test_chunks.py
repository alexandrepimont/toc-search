"""Test PDF loading and chunking using LangChain components."""
from pathlib import Path

from langchain_community.document_loaders import PyMuPDFLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter

from toc_search.config import Settings

ASSETS_DIR = Path(__file__).parent / "assets"
_settings = Settings(
    neo4j_uri="bolt://localhost:7687",
    neo4j_user="neo4j",
    neo4j_password="password",
)
CHUNK_SIZE = _settings.chunk_size
CHUNK_OVERLAP = _settings.chunk_overlap


def test_load_pdf():
    pdfs = sorted(ASSETS_DIR.glob("*.pdf"))
    assert pdfs, "No PDFs found in assets/"

    for pdf_path in pdfs:
        loader = PyMuPDFLoader(str(pdf_path))
        docs = loader.load()
        assert len(docs) > 0, f"{pdf_path.name}: no pages loaded"
        for doc in docs:
            assert doc.page_content, "Empty page content"
            assert "page" in doc.metadata
        print(f"  {pdf_path.name}: {len(docs)} pages loaded")


def test_split_text():
    sample = "A" * 2500
    splitter = RecursiveCharacterTextSplitter(chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP)
    chunks = splitter.split_text(sample)

    assert len(chunks) > 0, "No chunks produced"
    for chunk in chunks:
        assert 0 < len(chunk) <= CHUNK_SIZE, f"Unexpected chunk size {len(chunk)}"

    print(f"  split_text: {len(chunks)} chunks, all ≤ {CHUNK_SIZE} chars OK")


def test_chunk_count_on_pdf():
    pdfs = sorted(ASSETS_DIR.glob("*.pdf"))
    assert pdfs, "No PDFs found in assets/"

    splitter = RecursiveCharacterTextSplitter(chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP)
    for pdf_path in pdfs:
        loader = PyMuPDFLoader(str(pdf_path))
        docs = loader.load()
        chunks = splitter.split_documents(docs)
        assert len(chunks) > 0
        print(
            f"  {pdf_path.name}: {len(docs)} pages → {len(chunks)} chunks "
            f"(size={CHUNK_SIZE}, overlap={CHUNK_OVERLAP})"
        )
        print(f"    First chunk preview:\n      {chunks[0].page_content[:200]!r}")


if __name__ == "__main__":
    print("=== test_load_pdf ===")
    test_load_pdf()

    print("\n=== test_split_text ===")
    test_split_text()

    print("\n=== test_chunk_count_on_pdf ===")
    test_chunk_count_on_pdf()

    print("\nAll tests passed.")
