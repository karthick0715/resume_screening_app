"""Chunking and embedding (Task 6 of Resume_Scanner.ipynb).

Same model (BAAI/bge-large-en-v1.5), same query prefix for the JD side, same
60-word line-preserving chunker, same normalised embeddings (so cosine
similarity is a dot product). The model is loaded once, lazily, and shared.
"""
from __future__ import annotations

import logging
import threading

import numpy as np

log = logging.getLogger(__name__)


def chunk_text(text, max_words=60):
    """Group lines into chunks under a word budget.
    Never splits a line, so a bullet stays whole and can be quoted
    as evidence."""

    chunks, buffer, count = [], [], 0

    for line in text.split("\n"):

        line = line.strip()
        if not line:
            continue

        n = len(line.split())

        if count + n > max_words and buffer:
            chunks.append(" ".join(buffer))
            buffer, count = [], 0

        buffer.append(line)
        count += n

    if buffer:
        chunks.append(" ".join(buffer))

    return chunks


class Embedder:
    """Wraps the SentenceTransformer exactly as the notebook used it."""

    def __init__(self, model_name, query_prefix, max_words=60, batch_size=16, device="auto"):
        self.model_name = model_name
        self.query_prefix = query_prefix
        self.max_words = max_words
        self.batch_size = batch_size
        self.requested_device = device
        self.device = None
        self.dim = None
        self._model = None
        self._lock = threading.Lock()

    @property
    def loaded(self) -> bool:
        return self._model is not None

    def load(self):
        with self._lock:
            if self._model is not None:
                return self._model
            import torch
            from sentence_transformers import SentenceTransformer

            if self.requested_device == "auto":
                device = "cuda" if torch.cuda.is_available() else "cpu"
            else:
                device = self.requested_device
            log.info("Loading embedding model %s on %s", self.model_name, device)
            model = SentenceTransformer(self.model_name, device=device)
            getter = getattr(model, "get_embedding_dimension", None) or \
                model.get_sentence_embedding_dimension
            self.dim = int(getter())
            self.device = device
            self._model = model
            log.info("Embedding model ready (dim=%s)", self.dim)
            return model

    def embed(self, texts, is_query=False):
        """normalize_embeddings=True means cosine similarity is just a dot product."""
        model = self.load()

        if not texts:
            return np.zeros((0, self.dim), dtype="float32")

        if is_query:
            texts = [self.query_prefix + t for t in texts]

        return model.encode(texts,
                            batch_size=self.batch_size,
                            normalize_embeddings=True,
                            convert_to_numpy=True,
                            show_progress_bar=False)

    def embed_sections(self, sections, is_query=False):

        chunks = {s: chunk_text(t, self.max_words) for s, t in sections.items()}
        vecs = {s: self.embed(c, is_query=is_query) for s, c in chunks.items()}

        return chunks, vecs
