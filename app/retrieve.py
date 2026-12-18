"""Hybrid search: keyword scores (BM25) and embedding similarity, merged with reciprocal rank fusion."""
import json
import re

import numpy as np
from rank_bm25 import BM25Okapi

from app import config, ingest


def tokens(text):
    return re.findall(r"[a-z0-9]+", text.lower())


class Index:
    def __init__(self, chunks, vectors=None, embed_fn=ingest.embed):
        """With vectors=None the index is keyword-only (used in tests, which have no embedding model)."""
        self.chunks, self.vectors, self.embed_fn = chunks, vectors, embed_fn
        self.bm25 = BM25Okapi([tokens(c["text"]) for c in chunks])

    def search(self, query, k=4, mode="hybrid"):
        """Top-k chunks. mode is "hybrid", "bm25" or "embedding" (the last two are for comparison)."""
        rankings = []
        if mode in ("hybrid", "bm25"):
            rankings.append(np.argsort(-self.bm25.get_scores(tokens(query)), kind="stable"))
        if mode in ("hybrid", "embedding") and self.vectors is not None:
            similarity = self.vectors @ self.embed_fn([query], is_query=True)[0]
            rankings.append(np.argsort(-similarity, kind="stable"))
        # Reciprocal rank fusion: a chunk scores 1 / (60 + rank) in each ranking, and the scores add up.
        # It needs only the ranks, so the two very different score scales never have to be compared.
        fused = np.zeros(len(self.chunks))
        for ranking in rankings:
            fused[ranking] += 1.0 / (60 + np.arange(1, len(ranking) + 1))
        return [self.chunks[i] for i in np.argsort(-fused, kind="stable")[:k]]


_index = None


def get_index():
    """Load the saved index, building it on first use."""
    global _index
    if _index is None:
        chunk_file, vector_file = config.INDEX_DIR / "chunks.json", config.INDEX_DIR / "vectors.npy"
        if chunk_file.exists() and vector_file.exists():
            _index = Index(json.loads(chunk_file.read_text()), np.load(vector_file))
        else:
            _index = Index(*ingest.build())
    return _index


def search(query, k=4):
    return get_index().search(query, k)
