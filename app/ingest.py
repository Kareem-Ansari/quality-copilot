"""Split the documents in docs/ into chunks by heading and build the search index.

    python -m app.ingest

Each chunk gets an id like sop.md#scratches, which is what answers cite.
"""
import json
import re

import numpy as np

from app import config

QUERY_PREFIX = "Represent this sentence for searching relevant passages: "  # recommended for bge v1.5 queries


def slug(heading):
    return re.sub(r"[^a-z0-9]+", "-", heading.lower()).strip("-")


def chunk_file(path):
    """One chunk per '##' section. The document title is added to each chunk so it reads on its own."""
    title, chunks, heading, lines = path.stem, [], None, []

    def close():
        body = "\n".join(lines).strip()
        if heading and body:
            chunks.append({"id": f"{path.name}#{slug(heading)}", "source": path.name, "heading": heading,
                           "text": f"{title}: {heading}\n{body}"})

    for line in path.read_text().splitlines():
        if line.startswith("# "):
            title = line[2:].strip()
        elif line.startswith("## "):
            close()
            heading, lines = line[3:].strip(), []
        elif heading:
            lines.append(line)
    close()
    return chunks


def load_chunks():
    return [c for path in sorted(config.DOCS_DIR.glob("*.md")) for c in chunk_file(path)]


_model = None


def embed(texts, is_query=False):
    """Unit-length embedding vectors from a small sentence-embedding model."""
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer

        _model = SentenceTransformer(config.EMBEDDING_MODEL)
    if is_query:
        texts = [QUERY_PREFIX + t for t in texts]
    return np.asarray(_model.encode(texts, normalize_embeddings=True), dtype=np.float32)


def build(embed_fn=embed):
    chunks = load_chunks()
    vectors = embed_fn([c["text"] for c in chunks])
    config.INDEX_DIR.mkdir(exist_ok=True)
    (config.INDEX_DIR / "chunks.json").write_text(json.dumps(chunks, indent=1))
    np.save(config.INDEX_DIR / "vectors.npy", vectors)
    return chunks, vectors


if __name__ == "__main__":
    chunks, vectors = build()
    words = [len(c["text"].split()) for c in chunks]
    print(f"Indexed {len(chunks)} chunks from {len({c['source'] for c in chunks})} documents "
          f"({min(words)} to {max(words)} words each), vectors {vectors.shape}")
