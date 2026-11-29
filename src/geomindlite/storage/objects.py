"""Content-addressed object store: write-once, SHA-256 identity.

Layout: ``<objects>/<sha[:2]>/<sha[2:]>`` (workspace-storage spec,
"Content-addressed object store"). Writes are atomic and idempotent: the
second write of identical content keeps the first object's bytes. Mutation
and deletion are not operations of this store.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

_CHUNK = 1 << 20  # 1 MiB streaming hash


def _path_for(root: Path, digest: str) -> Path:
    return root / digest[:2] / digest[2:]


class ObjectStore:
    def __init__(self, root: Path) -> None:
        self.root = root
        root.mkdir(parents=True, exist_ok=True)

    # -- writes -----------------------------------------------------------

    def put_bytes(self, data: bytes) -> str:
        """Store bytes; returns the sha256 digest. Idempotent per digest."""
        digest = hashlib.sha256(data).hexdigest()
        target = _path_for(self.root, digest)
        if target.is_file():
            return digest
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.parent / f".tmp-{digest[:16]}-{os.getpid()}"
        tmp.write_bytes(data)
        try:
            os.link(tmp, target)
        except FileExistsError:
            pass  # concurrent writer won the race; content is identical
        finally:
            tmp.unlink(missing_ok=True)
        return digest

    def put_file(self, source: Path) -> str:
        """Stream a file into the store; returns the sha256 digest."""
        hasher = hashlib.sha256()
        with source.open("rb") as fh:
            while chunk := fh.read(_CHUNK):
                hasher.update(chunk)
        digest = hasher.hexdigest()
        target = _path_for(self.root, digest)
        if target.is_file():
            return digest
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.parent / f".tmp-{digest[:16]}-{os.getpid()}"
        try:
            with source.open("rb") as src, tmp.open("wb") as dst:
                while chunk := src.read(_CHUNK):
                    dst.write(chunk)
            os.link(tmp, target)
        except FileExistsError:
            pass
        finally:
            tmp.unlink(missing_ok=True)
        return digest

    # -- reads ------------------------------------------------------------

    def path_for(self, digest: str) -> Path:
        if not _is_digest(digest):
            raise ValueError(f"not a sha256 digest: {digest!r}")
        return _path_for(self.root, digest)

    def exists(self, digest: str) -> bool:
        return self.path_for(digest).is_file()

    def read_bytes(self, digest: str) -> bytes:
        return self.path_for(digest).read_bytes()

    def verify(self, digest: str) -> bool:
        """Re-hash the object on disk; False means corrupt or missing."""
        path = self.path_for(digest)
        if not path.is_file():
            return False
        hasher = hashlib.sha256()
        with path.open("rb") as fh:
            while chunk := fh.read(_CHUNK):
                hasher.update(chunk)
        return hasher.hexdigest() == digest

    def stats(self) -> dict[str, int]:
        count = 0
        total = 0
        for first in self.root.iterdir():
            if not first.is_dir():
                continue
            for obj in first.iterdir():
                if obj.is_file():
                    count += 1
                    total += obj.stat().st_size
        return {"objects": count, "bytes": total}


def _is_digest(value: str) -> bool:
    return len(value) == 64 and all(c in "0123456789abcdef" for c in value)
