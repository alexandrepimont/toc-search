"""
toc_search/cli/ingest.py — PDF ingestion command-line entry point.

Usage
-----
    # via uv
    uv run -m toc_search.cli.ingest

    # after `pip install -e .`
    toc-ingest

    # scan a custom directory
    TOC_ASSETS_DIR=/data/pdfs toc-ingest
"""
from __future__ import annotations

import sys

from dotenv import load_dotenv

from toc_search import ChunkRepository, Neo4jClient, Settings, ingest_directory


def main() -> None:
    load_dotenv()

    try:
        settings = Settings.from_env()
    except EnvironmentError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        sys.exit(1)

    client = Neo4jClient(settings)
    repo = ChunkRepository(client)

    already = repo.get_ingested_documents()
    ingested = ingest_directory(settings.assets_dir, repo, settings)

    if not ingested:
        print("No new PDFs to ingest.")
        if already:
            print(f"Already in Neo4j: {', '.join(sorted(already))}")
        return

    print(f"Ingested {len(ingested)} new PDF(s):")
    for name in ingested:
        print(f"  • {name}")


if __name__ == "__main__":
    main()
