"""Embedder protocol shared by all providers (text-embeddings spec)."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

import numpy as np


@runtime_checkable
class EmbedderProtocol(Protocol):
    """Minimal shape the ingest pipeline and retrieval depend on."""

    @property
    def space_id(self) -> str: ...

    @property
    def model_id(self) -> str: ...

    @property
    def dimension(self) -> int: ...

    def embed(self, texts: list[str]) -> np.ndarray:
        """Embed texts → (N, D) float32, L2-normalized rows."""
        ...
