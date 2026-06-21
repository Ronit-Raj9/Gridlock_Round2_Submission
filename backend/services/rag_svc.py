"""File-based SOP retrieval — keyword search over backend/data/sops/*.md."""
from __future__ import annotations

import os
import re
from functools import lru_cache

_SOP_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "sops")


@lru_cache(maxsize=1)
def _load_chunks() -> list[dict]:
    chunks: list[dict] = []
    if not os.path.isdir(_SOP_DIR):
        return chunks
    for fname in sorted(os.listdir(_SOP_DIR)):
        if not fname.endswith(".md"):
            continue
        path = os.path.join(_SOP_DIR, fname)
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        doc_id = fname.replace(".md", "")
        title = doc_id.replace("-", " ").title()
        for i, section in enumerate(re.split(r"\n(?=## )", text)):
            section = section.strip()
            if not section:
                continue
            heading = section.splitlines()[0].lstrip("# ").strip() if section.startswith("#") else title
            chunks.append({
                "doc_id": doc_id,
                "title": title,
                "section": heading,
                "text": section,
            })
            if i == 0 and not section.startswith("#"):
                chunks[-1]["section"] = "Overview"
    return chunks


def _score(query: str, text: str) -> float:
    q_tokens = {t for t in re.findall(r"[a-z0-9]+", query.lower()) if len(t) > 2}
    if not q_tokens:
        return 0.0
    body = text.lower()
    hits = sum(1 for t in q_tokens if t in body)
    return hits / len(q_tokens)


def query(query_text: str, k: int = 3) -> dict:
    """Keyword search with citations."""
    chunks = _load_chunks()
    if not chunks:
        return {
            "answer": "No SOP corpus loaded.",
            "citations": [],
            "confidence": 0.0,
            "grounded": False,
            "mode": "keyword",
        }

    ranked = sorted(
        ((c, _score(query_text, c["text"])) for c in chunks),
        key=lambda t: t[1], reverse=True,
    )
    top = [(c, s) for c, s in ranked if s > 0][:k]
    if not top:
        top = [(ranked[0][0], 0.1)] if ranked else []

    citations = [
        {
            "doc_id": c["doc_id"],
            "title": c["title"],
            "snippet": c["text"][:280].replace("\n", " "),
            "page": None,
            "source": c["title"],
            "section": c["section"],
        }
        for c, _ in top
    ]
    best = top[0][0]
    conf = round(min(0.95, top[0][1] + 0.35), 2) if top else 0.0
    answer = (
        f"Per BTP SOP ({best['title']} · {best['section']}): "
        f"{best['text'][:400].replace(chr(10), ' ')}"
    )
    if query_text:
        answer += f" [Query: {query_text[:80]}]"
    return {
        "answer": answer,
        "citations": citations,
        "confidence": conf,
        "grounded": conf >= 0.4,
        "mode": "keyword",
    }