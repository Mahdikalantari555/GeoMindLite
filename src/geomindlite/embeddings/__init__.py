"""Text embeddings: local ONNX provider + deterministic hashing fallback."""

from __future__ import annotations

from geomindlite.embeddings.factory import (
    EmbedderProtocol,
    build_embedder,
    checksum,
)
from geomindlite.embeddings.hashing_provider import HashingProvider
from geomindlite.embeddings.onnx_provider import OnnxProvider

__all__ = [
    "EmbedderProtocol",
    "HashingProvider",
    "OnnxProvider",
    "build_embedder",
    "checksum",
]
