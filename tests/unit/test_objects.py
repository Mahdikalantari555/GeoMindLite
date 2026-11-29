"""Object store: round-trip, dedupe, corruption detection, layout."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from geomindlite.storage.objects import ObjectStore


def test_round_trip(tmp_path: Path) -> None:
    store = ObjectStore(tmp_path / "objects")
    data = b"hello provenance chain"
    digest = store.put_bytes(data)
    assert digest == hashlib.sha256(data).hexdigest()
    assert store.read_bytes(digest) == data
    assert store.exists(digest)
    assert store.verify(digest)


def test_layout_two_level_prefix(tmp_path: Path) -> None:
    store = ObjectStore(tmp_path / "objects")
    digest = store.put_bytes(b"x")
    path = store.path_for(digest)
    assert path.parent == store.root / digest[:2]
    assert path.name == digest[2:]


def test_dedupe_identical_content(tmp_path: Path) -> None:
    store = ObjectStore(tmp_path / "objects")
    d1 = store.put_bytes(b"same")
    d2 = store.put_bytes(b"same")
    assert d1 == d2
    files = [
        p for p in store.root.rglob("*") if p.is_file() and not p.name.startswith(".")
    ]
    assert len(files) == 1


def test_put_file_streams(tmp_path: Path) -> None:
    store = ObjectStore(tmp_path / "objects")
    src = tmp_path / "src.bin"
    src.write_bytes(b"file-content")
    digest = store.put_file(src)
    assert store.read_bytes(digest) == b"file-content"


def test_verify_detects_corruption(tmp_path: Path) -> None:
    store = ObjectStore(tmp_path / "objects")
    digest = store.put_bytes(b"original")
    # tamper on disk
    store.path_for(digest).write_bytes(b"tampered")
    assert store.verify(digest) is False


def test_rejects_non_digest(tmp_path: Path) -> None:
    store = ObjectStore(tmp_path / "objects")
    with pytest.raises(ValueError):
        store.path_for("../../etc/passwd")
