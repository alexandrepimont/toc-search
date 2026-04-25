# toc-search

Geological PDF knowledge-base: ingest, search, and chat over **Table of Contents** and **geochemical data** (TOC %, VRo) stored in Neo4j.

---

## Architecture

```
toc_search/              ← importable Python package
  config.py              ← Settings  (all env vars in one place)
  prompts.py             ← SYSTEM_PROMPT, regex patterns, helpers
  db/
    client.py            ← Neo4jClient  (lazy connections)
    repository.py        ← ChunkRepository  (ALL Cypher queries)
  ingestion/
    pipeline.py          ← load_and_split / ingest_pdf / ingest_directory
  search/
    engine.py            ← answer_question  (no direct DB access)
  cli/
    ingest.py            ← toc-ingest  entry point
    chat.py              ← toc-chat    entry point

app.py                   ← Streamlit UI  (thin shell over the package)
main.py                  ← backward-compat shim → toc-ingest
```

**Neo4j is only ever touched through `ChunkRepository`.**
No Cypher appears anywhere else in the codebase.

---

## Prerequisites

| Tool | Version | Install |
|------|---------|---------|
| Python | 3.12 | <https://python.org> |
| [uv](https://docs.astral.sh/uv/) | latest | `pip install uv` |
| [Docker](https://docs.docker.com/get-docker/) | latest | platform installer |
| [Ollama](https://ollama.com) | latest | <https://ollama.com/download> |

---

## Quick start

### 1. Clone and configure

```bash
git clone https://github.com/your-org/toc-search.git
cd toc-search

cp .env.example .env
# edit .env — set NEO4J_PASSWORD and choose your Ollama models
```

### 2. Start Neo4j

```bash
docker compose up -d neo4j
# browser UI → http://localhost:7474  (neo4j / password)
```

### 3. Install Python dependencies

```bash
uv sync
```

### 4. Pull Ollama models

```bash
ollama pull nomic-embed-text   # embeddings
ollama pull {model}         # chat (or any model you prefer)
```

### 5. Drop PDFs and ingest

```bash
# Copy your PDF articles into the assets/ directory, then:
uv run -m toc_search.cli.ingest

# or, after `pip install -e .`:
toc-ingest
```

### 6. Chat or launch the UI

```bash
# Interactive REPL
uv run -m toc_search.cli.chat

# Single question
uv run -m toc_search.cli.chat "What is the TOC of the Akimeugah Formation?"

# Streamlit UI
uv run streamlit run app.py
```

---

## Environment variables

Copy `.env.example` → `.env` and adjust as needed.

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `NEO4J_URI` | yes | — | Bolt URI, e.g. `bolt://localhost:7687` |
| `NEO4J_USER` | yes | — | Neo4j username |
| `NEO4J_PASSWORD` | yes | — | Neo4j password |
| `OLLAMA_BASE_URL` | | `http://localhost:11434` | Ollama server URL |
| `EMBEDDING_MODEL` | | `nomic-embed-text` | Ollama embedding model |
| `CHAT_MODEL` | | `llama3:8b` | Ollama chat model |
| `CHUNK_SIZE` | | `1000` | Characters per chunk |
| `CHUNK_OVERLAP` | | `200` | Overlap between chunks |
| `VECTOR_INDEX_NAME` | | `chunk_embeddings` | Neo4j vector index name |
| `TOP_K_VECTOR` | | `10` | k for vector similarity search |
| `ASSETS_DIR` | | `./assets` | Directory scanned for PDFs |

---

## Using the package programmatically

```python
from dotenv import load_dotenv
from langchain_ollama import ChatOllama
from toc_search import Settings, Neo4jClient, ChunkRepository, answer_question

load_dotenv()
settings = Settings.from_env()
repo     = ChunkRepository(Neo4jClient(settings))
llm      = ChatOllama(model=settings.chat_model, base_url=settings.ollama_base_url)

reply = answer_question(
    "What is the vitrinite reflectance of the Akimeugah Basin?",
    repo,
    llm,
)
print(reply)
```

Ingest from a custom directory:

```python
from pathlib import Path
from toc_search import Settings, Neo4jClient, ChunkRepository, ingest_directory

settings = Settings.from_env()
repo     = ChunkRepository(Neo4jClient(settings))
ingested = ingest_directory(Path("/data/reports"), repo, settings)
print(f"Ingested: {ingested}")
```

---

## Entry points (after `pip install -e .`)

| Command | Description |
|---------|-------------|
| `toc-ingest` | Ingest new PDFs from `ASSETS_DIR` |
| `toc-chat` | Interactive REPL |
| `toc-chat "<question>"` | Single question, then exit |

---

## Scaling guide

| Stage | Neo4j | Ollama | Notes |
|-------|-------|--------|-------|
| **Local dev** | `docker compose up neo4j` | `ollama serve` | `.env` defaults work |
| **Sharing / team** | Docker Compose on a shared VM | Shared Ollama server | Point `OLLAMA_BASE_URL` to the server |
| **Open-source / CI** | Neo4j Aura Free tier | GitHub-hosted runner with Ollama | Use Aura connection string in `NEO4J_URI` |
| **Production** | Neo4j Aura Enterprise / self-hosted cluster | GPU server or cloud inference | Tune `CHUNK_SIZE`, `TOP_K_VECTOR`; add auth |

### Containerised deployment (app + Neo4j together)

```bash
# Build the app image and start both services
docker compose --profile app up --build
# Streamlit → http://localhost:8501
```

> **Note:** create a `Dockerfile` that runs `streamlit run app.py` to enable the `app` profile.

---

## Development

```bash
uv sync --extra dev
uv run pytest test_chunks.py -v
uv run ruff check .
```

---

## Project layout

```
.
├── toc_search/              ← Python package (pip install -e .)
│   ├── __init__.py
│   ├── config.py
│   ├── prompts.py
│   ├── db/
│   │   ├── client.py
│   │   └── repository.py
│   ├── ingestion/
│   │   └── pipeline.py
│   ├── search/
│   │   └── engine.py
│   └── cli/
│       ├── ingest.py
│       └── chat.py
├── app.py                   ← Streamlit UI
├── main.py                  ← shim → toc-ingest
├── assets/                  ← PDF articles (git-ignored)
├── .env.example             ← copy to .env and fill in values
├── .env                     ← local secrets (git-ignored)
├── docker-compose.yml
├── pyproject.toml
└── README.md
```

