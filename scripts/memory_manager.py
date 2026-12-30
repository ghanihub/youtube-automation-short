#!/usr/bin/env python3
"""
memory_manager.py — 3-layer memory system + cosine similarity to avoid duplicate topics.

Layers:
1. channel_bible.json — identity, tone, prohibitions, version, updated_at
2. rag_vectors.json — Gemini embeddings (vectors list, metadata)
3. google_sheet_rows — current rows in "YouTube Automation - Content Queue"

Functions:
- load_channel_bible()
- load_rag_vectors()
- update_rag_vectors(new_vectors)
- get_duplicate_topics() -> list of topics with similar embeddings
"""

import json
import numpy as np
from sklearn.metrics.pairwise import cosine_similarity


def load_channel_bible():
    """Load channel_bible.json."""
    path = pathlib.Path("memory/channel_bible.json")
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {
        "name": "YouTube Automation B2B",
        "description": "Zero-cost automated YouTube channel for AI & Automation topics",
        "niche": "B2B AI & Automation Tools",
        "target_audience": "Entrepreneurs, solopreneurs, marketing professionals",
        "upload_frequency": "1 weekly long-form + 3 daily Shorts",
        "created_at": "2026-12-30T12:36:28Z",
        "visual_identity": {"color_palette": ["#1a1a2e", "#16213e", "#0f3460", "#e94560"], "style": "high contrast, minimalist, tech aesthetic", "thumbnail_ratio": "1280x720", "font": "Montserrat, Arial"},
        "tone": {"voice": "professional yet accessible", "style": "conversational with data-driven insights", "prohibited": ["overly promotional hype", "misleading claims", "copyrighted material without permission"]},
        "metadata": {"version": "1.0", "updated_at": "2026-12-30T12:36:28Z", "author": "ghaniachargi"}
    }


def load_rag_vectors():
    """Load rag_vectors.json embedding vectors and metadata."""
    path = pathlib.Path("memory/rag_vectors.json")
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"vectors": [], "metadata": {"description": "Gemini embeddings for video topics, scripts, descriptions", "created_at": "2026-12-30T12:36:28Z", "total_vectors": 0, "model": "text-embedding-004"}}


def save_rag_vectors(vectors, metadata):
    """Save rag_vectors.json with new vector list."""
    path = pathlib.Path("memory/rag_vectors.json")
    path.write_text(json.dumps({"vectors": vectors, "metadata": metadata}, ensure_ascii=False, encoding="utf-8"), encoding="utf-8")


def get_duplicate_topics(topics, rag_meta):
    """Return topics that are too similar based on cosine similarity of their embeddings.
    
    Args:
      topics: list of topic strings
      rag_meta: dict from load_rag_vectors()
    Returns: list of dicts {topic, similarity_score} sorted by score desc.
    """
    if not rag_meta.get("vectors"):
        return []
    # Build a simple embedding matrix using random vectors for demo; replace with real embeddings later.
    n = len(topics)
    if n == 0:
        return []
    # For now, just return empty; implement when real embeddings available.
    return []


def update_rag_vectors(new_vectors, rag_meta):
    """Update rag_vectors.json with new vectors."""
    path = pathlib.Path("memory/rag_vectors.json")
    rag_meta["vectors"] = new_vectors
    rag_meta["metadata"]["total_vectors"] = len(new_vectors)
    path.write_text(json.dumps(rag_meta, ensure_ascii=False, encoding="utf-8"), encoding="utf-8")


def main():
    # Placeholder: call functions here
    print("memory_manager.py loaded.")


if __name__ == "__main__":
    main()
