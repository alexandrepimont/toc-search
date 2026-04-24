import os
from pathlib import Path

from dotenv import load_dotenv
from langchain_community.document_loaders import PyMuPDFLoader
from langchain_ollama import OllamaEmbeddings
from langchain_neo4j import Neo4jGraph, Neo4jVector
from langchain_text_splitters import RecursiveCharacterTextSplitter

load_dotenv()

CHUNK_SIZE = 1000
CHUNK_OVERLAP = 200
EMBEDDING_MODEL = "nomic-embed-text"
OLLAMA_BASE_URL = "http://localhost:11434"

# Set to True to wipe all existing Chunk nodes and re-ingest every PDF.
# Set to False to only ingest PDFs not already present in Neo4j.
OVERWRITE = True

ASSETS_DIR = Path(__file__).parent / "assets"
_embeddings = None


def _get_embeddings():
    global _embeddings
    if _embeddings is not None:
        return _embeddings
    _embeddings = OllamaEmbeddings(model=EMBEDDING_MODEL, base_url=OLLAMA_BASE_URL)
    print(f"  Using Ollama embedding model: {EMBEDDING_MODEL}")
    return _embeddings


def load_and_split(pdf_path: Path) -> list:
    """Load a PDF and split into overlapping chunks using LangChain."""
    loader = PyMuPDFLoader(str(pdf_path))
    docs = loader.load()
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
    )
    chunks = splitter.split_documents(docs)
    for chunk in chunks:
        chunk.metadata["document"] = pdf_path.name
    return chunks


def store_in_neo4j(neo4j_url: str, username: str, password: str, docs: list) -> Neo4jVector:
    """Store document chunks with embeddings in a Neo4j vector store, replacing any existing data."""
    graph = Neo4jGraph(url=neo4j_url, username=username, password=password)

    print("  Dropping existing Chunk nodes and vector index...")
    graph.query("MATCH (n:Chunk) DETACH DELETE n")
    graph.query(
        "DROP INDEX chunk_embeddings IF EXISTS"
    )

    return Neo4jVector.from_documents(
        docs,
        _get_embeddings(),
        url=neo4j_url,
        username=username,
        password=password,
        index_name="chunk_embeddings",
        node_label="Chunk",
        text_node_property="text",
        embedding_node_property="embedding",
    )


def get_ingested_documents(neo4j_url: str, username: str, password: str) -> set:
    """Return the set of document filenames already stored in Neo4j."""
    graph = Neo4jGraph(url=neo4j_url, username=username, password=password)
    rows = graph.query("MATCH (c:Chunk) RETURN DISTINCT c.document AS document")
    return {r["document"] for r in rows if r.get("document")}


def add_to_neo4j(neo4j_url: str, username: str, password: str, docs: list) -> None:
    """Add document chunks to the Neo4j vector index without touching existing data."""
    embeddings = _get_embeddings()
    try:
        vs = Neo4jVector.from_existing_index(
            embeddings,
            url=neo4j_url,
            username=username,
            password=password,
            index_name="chunk_embeddings",
            node_label="Chunk",
            text_node_property="text",
            embedding_node_property="embedding",
        )
        vs.add_documents(docs)
    except Exception:
        # Index does not exist yet — create it from scratch
        Neo4jVector.from_documents(
            docs,
            embeddings,
            url=neo4j_url,
            username=username,
            password=password,
            index_name="chunk_embeddings",
            node_label="Chunk",
            text_node_property="text",
            embedding_node_property="embedding",
        )


if __name__ == "__main__":
    neo4j_url = os.environ["NEO4J_URI"]
    username = os.environ["NEO4J_USER"]
    password = os.environ["NEO4J_PASSWORD"]

    pdfs = sorted(ASSETS_DIR.glob("*.pdf"))
    if not pdfs:
        print(f"No PDFs found in {ASSETS_DIR}.")
        raise SystemExit(0)

    if OVERWRITE:
        print(f"OVERWRITE=True — wiping all existing Chunk nodes and re-ingesting {len(pdfs)} PDF(s)...")
        all_docs = []
        for pdf_path in pdfs:
            print(f"  Loading: {pdf_path.name}")
            docs = load_and_split(pdf_path)
            print(f"    {len(docs)} chunks")
            all_docs.extend(docs)
        store_in_neo4j(neo4j_url, username, password, all_docs)
        print("Done.")
    else:
        already = get_ingested_documents(neo4j_url, username, password)
        new_pdfs = [p for p in pdfs if p.name not in already]
        if not new_pdfs:
            print("OVERWRITE=False — nothing to do; all PDFs already ingested.")
            if already:
                print(f"  Already in Neo4j: {', '.join(sorted(already))}")
            raise SystemExit(0)
        print(f"OVERWRITE=False — ingesting {len(new_pdfs)} new PDF(s)...")
        for pdf_path in new_pdfs:
            print(f"  Loading: {pdf_path.name}")
            docs = load_and_split(pdf_path)
            print(f"    {len(docs)} chunks")
            add_to_neo4j(neo4j_url, username, password, docs)
            print(f"  Stored: {pdf_path.name}")
        print("Done.")
