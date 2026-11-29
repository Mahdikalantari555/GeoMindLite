"""Deterministic offline embedder: character-n-gram hashing (no network,
no model files). Ported from GeoMind's HashingTextEmbedder with a 384-dim
space so both providers share the pinned vec0 table dimension."""

from __future__ import annotations

import hashlib
import re

import numpy as np

_NGRAM = 3
_DIMENSION = 384
_TOKEN_RE = re.compile(r"[a-z0-9_]+", re.IGNORECASE)


def _l2_normalize(vectors: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(vectors, axis=1, keepdims=True).clip(min=1e-12)
    return (vectors / norms).astype(np.float32)


class HashingProvider:
    """Hash n-gram TF embedder with a fixed, offline-safe vector space.

    Pure function of text: identical input produces identical vectors
    across processes and platforms (text-embeddings spec).
    """

    space_id = "text.hashing.v1.384"

    def __init__(
        self, *, dimension: int = _DIMENSION, model_id: str = "hashing-ngram-v1"
    ) -> None:
        self._dimension = dimension
        self._model_id = model_id

    @property
    def model_id(self) -> str:
        return self._model_id

    @property
    def dimension(self) -> int:
        return self._dimension

    def embed(self, texts: list[str]) -> np.ndarray:
        vectors = np.zeros((len(texts), self._dimension), dtype=np.float32)
        for row, text in enumerate(texts):
            for token in self._tokenize(text):
                idx = self._hash_token(token) % self._dimension
                vectors[row, idx] += 1.0
        return _l2_normalize(vectors)

    def _tokenize(self, text: str) -> list[str]:
        words = _TOKEN_RE.findall(text.lower())
        tokens: list[str] = []
        for word in words:
            if len(word) < _NGRAM:
                tokens.append(word)
                continue
            tokens.extend(word[i : i + _NGRAM] for i in range(len(word) - _NGRAM + 1))
        return tokens

    @staticmethod
    def _hash_token(token: str) -> int:
        digest = hashlib.md5(token.encode("utf-8"), usedforsecurity=False).digest()
        return int.from_bytes(digest[:4], "little")
