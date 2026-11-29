"""Local ONNX text embedder: huggingface-hub download + tokenizers +
onnxruntime, mean pooling + L2 norm. Ported from GeoMind's
OnnxTextEmbedder (session cached at module level — GeoMind audit P-072)."""

from __future__ import annotations

import logging
import os
import threading
from pathlib import Path
from typing import Any

import numpy as np

log = logging.getLogger("geomindlite.embeddings")

_DEFAULT_MODEL = "Xenova/all-MiniLM-L6-v2"
_DIMENSION = 384
_SESSIONS: dict[str, tuple[Any, Any]] = {}
_SESSIONS_LOCK = threading.Lock()


class EmbeddingUnavailable(RuntimeError):
    """Raised when the ONNX model is not cached and offline forbids download."""


def _safe_name(model_name: str) -> str:
    return model_name.replace("/", "-").replace(".", "-")


def _download_model(model_name: str) -> Path:
    """Fetch tokenizer.json + quantized ONNX weights from the HF hub."""
    from huggingface_hub import snapshot_download

    path = snapshot_download(
        repo_id=model_name,
        allow_patterns=[
            "tokenizer.json",
            "config.json",
            "onnx/model_quantized.onnx",
            "onnx/model.onnx",
        ],
    )
    return Path(path)


def _resolve_model_dir(model_name: str, offline: bool) -> Path:
    root = Path(os.environ.get("GEOMINDLITE_EMBEDDING_ROOT", "")).expanduser()
    if not str(root):
        root = Path.home() / ".cache" / "huggingface" / "hub"
    candidate = root / ("models--" + model_name.replace("/", "--"))
    if candidate.is_dir():
        return _find_snapshot(candidate)
    try:
        from huggingface_hub import scan_cache_dir

        for repo in scan_cache_dir().repos:
            if repo.repo_id == model_name:
                return Path(repo.repo_on_disk)
    except Exception:  # noqa: BLE001 — cache scan is best-effort
        pass
    if offline:
        raise EmbeddingUnavailable(
            f"ONNX model '{model_name}' is not cached locally and offline=true."
        )
    return _download_model(model_name)


def _find_snapshot(model_dir: Path) -> Path:
    snapshots = model_dir / "snapshots"
    if snapshots.is_dir():
        for snapshot in sorted(snapshots.iterdir()):
            if snapshot.is_dir():
                return snapshot
    return model_dir


def _load(model_name: str, offline: bool) -> tuple[Any, Any]:
    """Load (session, tokenizer), cached per model at module level."""
    with _SESSIONS_LOCK:
        cached = _SESSIONS.get(model_name)
        if cached is not None:
            return cached
        try:
            import onnxruntime as ort
            from tokenizers import Tokenizer
        except ImportError as exc:  # pragma: no cover — declared deps
            raise EmbeddingUnavailable("onnxruntime/tokenizers missing") from exc

        model_dir = _resolve_model_dir(model_name, offline)
        onnx_file = None
        for candidate in (
            model_dir / "onnx" / "model_quantized.onnx",
            model_dir / "model_quantized.onnx",
            model_dir / "onnx" / "model.onnx",
            model_dir / "model.onnx",
        ):
            if candidate.is_file():
                onnx_file = candidate
                break
        tok_file = model_dir / "tokenizer.json"
        if onnx_file is None or not tok_file.is_file():
            raise EmbeddingUnavailable(
                f"ONNX model '{model_name}' incomplete at {model_dir}"
            )
        session = ort.InferenceSession(
            str(onnx_file), providers=["CPUExecutionProvider"]
        )
        tokenizer = Tokenizer.from_file(str(tok_file))
        _SESSIONS[model_name] = (session, tokenizer)
        log.info("embedding model loaded: %s (%s)", model_name, onnx_file.name)
        return session, tokenizer


class OnnxProvider:
    """Dense text embeddings via a quantized ONNX export (CPU)."""

    def __init__(
        self, model_name: str = _DEFAULT_MODEL, *, offline: bool = False
    ) -> None:
        self.model_name = model_name
        self._offline = offline

    @property
    def space_id(self) -> str:
        return f"text.onnx.{_safe_name(self.model_name)}.{_DIMENSION}"

    @property
    def model_id(self) -> str:
        return self.model_name

    @property
    def dimension(self) -> int:
        return _DIMENSION

    def embed(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, _DIMENSION), dtype=np.float32)
        session, tokenizer = _load(self.model_name, self._offline)
        encoded = tokenizer.encode_batch(texts)
        input_ids = np.array([e.ids for e in encoded], dtype=np.int64)
        attention_mask = np.array([e.attention_mask for e in encoded], dtype=np.int64)
        inputs: dict[str, np.ndarray] = {
            "input_ids": input_ids,
            "attention_mask": attention_mask,
        }
        try:
            expected = {i.name for i in session.get_inputs()}
        except Exception:  # noqa: BLE001
            expected = set(inputs)
        if "token_type_ids" in expected:
            inputs["token_type_ids"] = np.zeros_like(input_ids)
        outputs = session.run(None, inputs)
        last_hidden = np.asarray(outputs[0], dtype=np.float32)
        mask = attention_mask[:, :, None].astype(np.float32)
        summed = (last_hidden * mask).sum(axis=1)
        counts = mask.sum(axis=1).clip(min=1e-9)
        pooled = summed / counts
        norms = np.linalg.norm(pooled, axis=1, keepdims=True).clip(min=1e-12)
        return (pooled / norms).astype(np.float32)
