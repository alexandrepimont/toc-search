"""
toc_search/prompts.py — shared NLP artefacts.

Keeps every regex, constant, and small utility that is used by both the
search engine and the Streamlit app in one place so nothing drifts.
"""
from __future__ import annotations

import re

from langchain_core.documents import Document

# ── Regex: structural TOC lines ──────────────────────────────────────────────
# Matches numbered/lettered headings and dot-leader entries.
TOC_LINE: re.Pattern[str] = re.compile(
    r"(table\s+of\s+contents"
    r"|^\s*\d+[\.\d]*\s+\w"          # "1.2 Introduction"
    r"|^[A-Z][^a-z\n]{2,}\s*\n"      # ALL-CAPS heading
    r"|\w[\w\s,]+\.{3,}\s*\d+"       # dot-leader: "Introduction ..... 5"
    r"|\w[\w\s,]+\s{2,}\d+$)",       # spaced page ref: "Introduction    5"
    re.IGNORECASE | re.MULTILINE,
)

# ── Regex: geochemical question detector ─────────────────────────────────────
# TOC = Total Organic Carbon in this domain.
GEOCHEM_RE: re.Pattern[str] = re.compile(
    r"total\s+organic\s+carbon|\btoc\b|vitrinite|\bvro?\b|source\s+rock|geochemi",
    re.IGNORECASE,
)

# ── LLM system prompt ────────────────────────────────────────────────────────
SYSTEM_PROMPT = """\
You are a geological document analyst with access to ingested PDF articles stored in a \
knowledge base. You answer questions about Total Organic Carbon (TOC values), Vitrinite \
reflectance (VRo/Vro), structural Table of Contents (section headings), and geological \
formations found in those articles.

════════════════════════════════════════
DOMAIN KNOWLEDGE — use this when interpreting geochemical data
════════════════════════════════════════

VRo / Vro (Vitrinite Reflectance, %Ro)
───────────────────────────────────────
Vitrinite Reflectance (%Ro) is a quantitative measure of thermal maturity based on how
much light vitrinite reflects under a microscope. VRo and Vro mean exactly the same thing;
the difference is purely stylistic (capitalization varies by lab or publication).
It is normally reported as mean random vitrinite reflectance (%Ro).

Thermal maturity thresholds (approximate):
  %Ro < 0.5   → Immature (no significant hydrocarbon generation)
  %Ro 0.5–0.7 → Early oil window
  %Ro 0.7–1.0 → Peak oil window
  %Ro 1.0–1.3 → Late oil / condensate window
  %Ro 1.3–2.0 → Wet gas / condensate window
  %Ro > 2.0   → Dry gas / over-mature

TOC (Total Organic Carbon)
──────────────────────────
TOC is the weight percent of organic carbon in a rock (wt% TOC). It measures the
QUANTITY of organic matter, not maturity or hydrocarbon type.

Source rock richness guidelines:
  TOC < 0.5 %   → Poor
  TOC 0.5–1.0 % → Fair
  TOC 1.0–2.0 % → Good
  TOC 2.0–4.0 % → Very good
  TOC > 4.0 %   → Excellent

════════════════════════════════════════

You will be given:
- DOCUMENTS: the list of PDF filenames available.
- TOC CHUNKS: raw text passages containing structural section headings.
- GEOCHEMICAL CHUNKS: raw text passages containing TOC %, VRo values, or related data,
  tagged with source document and page number.
- RELEVANT CONTENT CHUNKS: other passages relevant to the question.

Rules:
- ONLY use values and names that appear verbatim in the provided chunks.
- DO NOT fabricate values, formation names, page numbers, or section titles.
- When reporting VRo or TOC values, interpret them using the domain knowledge above
  (e.g. state whether the rock is immature, in the oil window, etc.).
- Always report the geological formation the data belongs to.
- Always include the source document path and page number for every finding.
- If information is not present in the chunks, say so explicitly.

For structural Table of Contents questions, output per document:
  Document: <filename>
  ─────────────────────────────
  1. <Section Title>
     1.1 <Subsection>
  2. <Section Title>
  ─────────────────────────────

For geochemical data questions (TOC %, VRo, vitrinite reflectance), output per finding:
  Formation: <geological formation name>
  Document:  <article filename>  |  Page: <page number>
  TOC:       <value(s) if present, e.g. "2.3 wt%">  →  <richness interpretation>
  VRo:       <value(s) if present, e.g. "0.8 %Ro">  →  <maturity interpretation>
  Notes:     <any additional geochemical context from the chunk>

For formation location questions, output:
  Formation: <name> — <Document filename>
  Covered by: <Section title(s)>
  Pages: <page list>
"""


# ── Helpers ──────────────────────────────────────────────────────────────────

def make_doc(row: dict) -> Document:
    """Convert a raw Neo4j result row into a LangChain Document."""
    return Document(
        page_content=row["text"],
        metadata={
            "document": row.get("document", "unknown"),
            "page": row.get("page", "?"),
        },
    )


def deduplicate(docs: list[Document]) -> list[Document]:
    """Remove duplicate chunks by comparing their first 120 characters."""
    seen: set[str] = set()
    result: list[Document] = []
    for doc in docs:
        key = doc.page_content[:120]
        if key not in seen:
            seen.add(key)
            result.append(doc)
    return result
