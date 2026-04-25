"""
toc_search/cli/chat.py — interactive REPL and single-question CLI.

Usage
-----
    # Interactive REPL
    uv run -m toc_search.cli.chat

    # Single question then exit
    uv run -m toc_search.cli.chat "What sections cover the Akimeugah Basin?"

    # after `pip install -e .`
    toc-chat
    toc-chat "retrieve TOC for all formations"
"""
from __future__ import annotations

import sys

from dotenv import load_dotenv
from langchain_ollama import ChatOllama

from toc_search import ChunkRepository, Neo4jClient, Settings, answer_question


def main() -> None:
    load_dotenv()

    try:
        settings = Settings.from_env()
    except EnvironmentError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        sys.exit(1)

    client = Neo4jClient(settings)
    repo = ChunkRepository(client)
    llm = ChatOllama(
        model=settings.chat_model,
        base_url=settings.ollama_base_url,
        temperature=0,
    )

    print("Loading knowledge base…")
    documents = repo.list_documents()
    if not documents:
        print(
            "No documents found in Neo4j. Run `toc-ingest` first.",
            file=sys.stderr,
        )
        sys.exit(1)

    print(f"Ready — {len(documents)} document(s) indexed.\n")

    # Single-question mode: answer and exit.
    if len(sys.argv) > 1:
        question = " ".join(sys.argv[1:])
        print(f"> {question}\n")
        print(answer_question(question, repo, llm, documents=documents))
        return

    # Interactive REPL.
    print("Ask a question about the articles (Ctrl-C to quit).\n")
    while True:
        try:
            question = input("> ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nBye.")
            break
        if not question:
            continue
        reply = answer_question(question, repo, llm, documents=documents)
        print(f"\n{reply}\n")


if __name__ == "__main__":
    main()
