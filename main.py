import os

from pathlib import Path

from dotenv import load_dotenv

from document_processor import add_to_neo4j, get_ingested_documents, load_and_split

load_dotenv()

NEO4J_URI = os.environ["NEO4J_URI"]
NEO4J_USER = os.environ["NEO4J_USER"]
NEO4J_PASSWORD = os.environ["NEO4J_PASSWORD"]

ASSETS_DIR = Path(__file__).parent / "assets"


def main() -> None:
    already_ingested = get_ingested_documents(NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD)

    new_pdfs = [p for p in sorted(ASSETS_DIR.glob("*.pdf")) if p.name not in already_ingested]

    if not new_pdfs:
        print("No new PDFs to ingest.")
        if already_ingested:
            print(f"Already in Neo4j: {', '.join(sorted(already_ingested))}")
        return

    for pdf_path in new_pdfs:
        print(f"Loading: {pdf_path.name}")
        docs = load_and_split(pdf_path)
        print(f"  {len(docs)} chunks")
        print("  Storing in Neo4j...")
        add_to_neo4j(NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD, docs)
        print("  Done.")

    print(f"\nIngested {len(new_pdfs)} new PDF(s).")


if __name__ == "__main__":
    main()
