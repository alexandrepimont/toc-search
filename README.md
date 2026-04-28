# toc-search

Geological PDF knowledge-base: ingest, search, and chat over **Total Organic Carbon (TOC %)** and **Vitrinite Reflectance (VRo)** data stored in Neo4j.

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
    engine.py            ← answer_question / stream_answer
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

Install these before doing anything else:

| Tool | Purpose | Install |
|------|---------|---------|
| [Python 3.12](https://python.org) | Run the app locally | python.org |
| [uv](https://docs.astral.sh/uv/) | Python dependency manager | `pip install uv` |
| [Docker Desktop](https://docs.docker.com/get-docker/) | Runs Neo4j | docker.com |
| [Ollama](https://ollama.com/download) | Runs the LLM and embedding models | ollama.com |

---

## First-time setup (run once)

### Step 1 — Configure environment

```bat
copy .env.example .env
```

The defaults in `.env` work out of the box for local development. Only change them if you need a different password or model.

### Step 2 — Install Python dependencies

```bat
uv sync
```

### Step 3 — Pull Ollama models

Make sure Ollama is installed, then run:

```bat
setup-ollama.bat
```

This script:
1. Starts the Ollama service if it isn't already running
2. Reads `EMBEDDING_MODEL` and `CHAT_MODEL` from `.env`
3. Pulls both models (downloads ~5 GB on first run — this takes time)

> Re-run `setup-ollama.bat` any time you change the model names in `.env`.

### Step 4 — Add PDF articles

Copy your geological PDF files into the `assets/` folder:

```
assets/
  my-article.pdf
  another-paper.pdf
```

---

## Daily use — starting the app

```bat
start.bat
```

This script:
1. Checks Docker Desktop is running
2. Starts the Neo4j container (waits until healthy)
3. Opens Streamlit at <http://localhost:8501>

On **first run** Neo4j downloads the APOC plugin (~1–3 min). Subsequent starts are fast.

Once the UI is open, use the **Upload articles** panel in the sidebar to ingest your PDFs into Neo4j, then start chatting.

---

## Scripts reference

| Script | When to run | What it does |
|--------|-------------|--------------|
| `setup-ollama.bat` | Once, and after changing models | Starts Ollama, pulls models from `.env` |
| `start.bat` | Every time | Starts Neo4j + Streamlit UI |

---

## CLI usage (advanced)

After `uv sync`:

```bat
REM Ingest PDFs from assets/ into Neo4j
uv run -m toc_search.cli.ingest

REM Interactive chat REPL
uv run -m toc_search.cli.chat

REM Single question, then exit
uv run -m toc_search.cli.chat "What is the TOC of the Akimeugah Formation?"
```

---

## Containerised deployment (app + Neo4j in Docker)

Both services run inside Docker. Ollama still runs on the host. Run `setup-ollama.bat` first.

```bat
REM First run — builds the image (takes a few minutes)
docker compose --profile app up -d --build

REM Subsequent starts
docker compose --profile app up -d
```

- Streamlit UI → <http://localhost:8501>
- Neo4j browser → <http://localhost:7474>

The `assets/` folder is bind-mounted into the container — drop PDFs there on the host.

**Connecting to the Neo4j browser:**  
Change the default Connect URL to `bolt://localhost:7687` (the browser defaults to a cloud Aura URL).  
Username: `neo4j` / Password: the value of `NEO4J_PASSWORD` in `.env`.

**Troubleshooting:**

| Symptom | Fix |
|---------|-----|
| `Connection to instance failed` in Neo4j browser | Set Connect URL to `bolt://localhost:7687` |
| App stuck "connecting" | Neo4j still starting — run `docker compose logs -f neo4j` and wait for `Remote interface available` |
| Auth error / password rejected | Stale volume: `docker compose down -v` then restart (re-ingest PDFs after) |
| `No PDFs found in /app/assets` | Drop PDFs into the local `assets/` folder |
| Ollama unreachable | Run `setup-ollama.bat`; `OLLAMA_BASE_URL` is auto-set to `host.docker.internal:11434` in Compose |

---

## Environment variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `NEO4J_URI` | yes | — | `bolt://localhost:7687` for local dev |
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

## Development

```bat
uv sync --extra dev
uv run pytest test_chunks.py -v
uv run ruff check .
```

---

## Project layout

```
.
├── toc_search/              ← Python package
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
├── setup-ollama.bat         ← one-time: start Ollama + pull models
├── start.bat                ← daily: start Neo4j + Streamlit
├── docker-compose.yml
├── Dockerfile               ← for containerised deployment only
├── pyproject.toml
└── README.md
```