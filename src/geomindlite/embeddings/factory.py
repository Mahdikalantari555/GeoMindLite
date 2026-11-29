"""Embedder factory: settings → provider, with offline fallback and
content checksums for vector reuse (text-embeddings spec)."""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path

from geomindlite.config import WorkspaceSettings
from geomindlite.embeddings.hashing_provider import HashingProvider
from geomindlite.embeddings.onnx_provider import EmbeddingUnavailable, OnnxProvider
from geomindlite.embeddings.protocol import EmbedderProtocol

log = logging.getLogger("geomindlite.embeddings")


def checksum(text: str) -> str:
    """Content checksum for vector reuse (sha256, first 16 hex)."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _model_cached(model_name: str) -> bool:
    try:
        from huggingface_hub import scan_cache_dir

        for repo in scan_cache_dir().repos:
            if repo.repo_id == model_name:
                return True
    except Exception:  # noqa: BLE001
        pass
    return False


def build_embedder(settings: WorkspaceSettings) -> EmbedderProtocol:
    """Resolve the settings' embedding provider.

    - ``onnx`` (default): use the local model; when offline forbids download
      and nothing is cached, fall back to hashing (degraded) per spec.
    - ``hashing``: deterministic fallback, always available.
    """
    provider = settings.embedding_provider
    model = settings.embedding_model
    offline = settings.offline

    if provider == "hashing":
        return HashingProvider()
    # onnx (default) — or anything unrecognized falls back to onnx semantics
    if offline and not _model_cached(model):
        log.warning(
            "offline=true and '%s' not cached — using hashing embedder (degraded)",
            model,
        )
        return HashingProvider()
    try:
        return OnnxProvider(model, offline=offline)
    except EmbeddingUnavailable:
        if offline:
            log.warning("embedding model unavailable offline — hashing fallback")
            return HashingProvider()
        raise


def embedding_root_default() -> Path:
    return Path.home() / ".cache" / "huggingface" / "hub"
