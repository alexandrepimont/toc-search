"""
main.py — thin shim kept for `uv run main.py` backward-compatibility.

Prefer the proper entry point:
    uv run -m toc_search.cli.ingest
    toc-ingest          (after pip install -e .)
"""
from toc_search.cli.ingest import main

if __name__ == "__main__":
    main()
