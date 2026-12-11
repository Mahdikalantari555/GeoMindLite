"""Scene service: download pipeline (idempotent) + registry queries."""

from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from geomindlite.analysis import register_scene_layers
from geomindlite.errors import GeoLiteError
from geomindlite.scenes.adapter import DownloadOutcome, SceneAdapter
from geomindlite.workspace import Workspace

log = logging.getLogger("geomindlite.scenes")

ProgressFn = Any  # (value: float, stage: str | None) -> None


@dataclass
class SceneRegistration:
    scene_row_id: str
    scene_id: str
    asset_id: str
    revision_id: str
    digest: str
    reused: bool = False


def bundle_digest(outcome: DownloadOutcome) -> str:
    """Content digest over sorted (filename, file sha256) pairs."""
    hasher = hashlib.sha256()
    for path in sorted(outcome.files, key=lambda p: p.name):
        file_hasher = hashlib.sha256()
        with path.open("rb") as fh:
            while chunk := fh.read(1 << 20):
                file_hasher.update(chunk)
        hasher.update(f"{path.name}:{file_hasher.hexdigest()}\n".encode())
    return hasher.hexdigest()


def find_scene_registration(
    workspace: Workspace, roi_id: str, scene_id: str
) -> dict[str, Any] | None:
    def lookup(conn: sqlite3.Connection) -> dict[str, Any] | None:
        row = conn.execute(
            "SELECT id, digest, directory, asset_id, revision_id"
            " FROM scene WHERE roi_id = ? AND scene_id = ?",
            (roi_id, scene_id),
        ).fetchone()
        if row is None:
            return None
        return {
            "id": row["id"],
            "digest": row["digest"],
            "directory": row["directory"],
            "asset_id": row["asset_id"],
            "revision_id": row["revision_id"],
        }

    return workspace.db.read(lookup)


def register_scene(
    workspace: Workspace,
    roi_id: str | None,
    outcome: DownloadOutcome,
    digest: str,
    sensor: str,
) -> SceneRegistration:
    """Register a downloaded scene + raster asset/revision (one txn)."""
    scene_row_id = uuid.uuid4().hex[:16]
    asset_id = uuid.uuid4().hex[:16]
    revision_id = uuid.uuid4().hex[:16]

    def persist(conn: sqlite3.Connection) -> None:
        # asset/revision provenance for the raster bundle
        conn.execute(
            "INSERT INTO asset (id, kind, title, source_path, metadata)"
            " VALUES (?, 'raster', ?, ?, ?)",
            (
                asset_id,
                f"{sensor}:{outcome.scene_id}",
                str(outcome.directory),
                json.dumps({"sensor": sensor, "scene_id": outcome.scene_id}),
            ),
        )
        conn.execute(
            "INSERT INTO asset_revision"
            " (id, asset_id, hash, mime_type, size_bytes, parser_version, metadata)"
            " VALUES (?, ?, ?, 'image/tiff', ?, 'scene-bundle-1', ?)",
            (
                revision_id,
                asset_id,
                digest,
                sum(p.stat().st_size for p in outcome.files if p.is_file()),
                json.dumps({"directory": str(outcome.directory)}),
            ),
        )
        conn.execute(
            "UPDATE asset SET current_revision_id = ? WHERE id = ?",
            (revision_id, asset_id),
        )
        conn.execute(
            "INSERT INTO scene (id, roi_id, sensor, scene_id, scene_date, cloud_cover,"
            " directory, digest, asset_id, revision_id, metadata)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                scene_row_id,
                roi_id,
                sensor,
                outcome.scene_id,
                outcome.metadata.get("date"),
                outcome.metadata.get("cloud_cover"),
                str(outcome.directory),
                digest,
                asset_id,
                revision_id,
                json.dumps(outcome.metadata.get("bands", {})),
            ),
        )

    workspace.db.write(persist)
    return SceneRegistration(
        scene_row_id=scene_row_id,
        scene_id=outcome.scene_id,
        asset_id=asset_id,
        revision_id=revision_id,
        digest=digest,
    )


def _build_overviews(files: list[Path]) -> None:
    """Best-effort overview build for fast tile reads (audit P-077)."""
    try:
        import rasterio
        from rasterio.enums import Resampling

        factors = [2, 4, 8]
        for path in files:
            with rasterio.open(path, "r+") as dst:
                dst.build_overviews(factors, Resampling.average)
    except Exception:  # noqa: BLE001 — tiles still work without overviews
        log.warning("overview build failed (non-fatal)", exc_info=True)


async def run_download(
    workspace: Workspace,
    adapter: SceneAdapter,
    sensor: str,
    roi_id: str,
    roi_geometry: dict,
    date_range: tuple[str, str],
    scene_id: str,
    *,
    on_progress: ProgressFn = None,
) -> SceneRegistration:
    """Download one scene idempotently (scene-acquisition spec)."""

    def progress(value: float, stage: str | None = None) -> None:
        if on_progress:
            on_progress(value, stage)

    progress(0.05, "checking-registry")
    existing = find_scene_registration(workspace, roi_id, scene_id)
    if existing is not None:
        existing_files = list(Path(existing["directory"]).glob("*.tif*"))
        register_scene_layers(
            workspace, existing["id"], existing_files, sensor, existing["digest"]
        )
        progress(1.0, "done")
        return SceneRegistration(
            scene_row_id=existing["id"],
            scene_id=scene_id,
            asset_id=existing["asset_id"] or "",
            revision_id=existing["revision_id"] or "",
            digest=existing["digest"],
            reused=True,
        )

    progress(0.15, "downloading")
    output_dir = workspace.root / "scenes" / f"{sensor}_{scene_id[:32]}"
    outcomes = adapter.download(
        roi_geometry,
        date_range,
        output_dir,
        selected_ids=[scene_id],
        on_progress=on_progress,
    )
    if not outcomes:
        raise GeoLiteError(
            "download_failed", "Adapter returned no outcome.", http_status=502
        )
    outcome = outcomes[0]
    live_files = [p for p in outcome.files if p.is_file()]
    if not live_files:
        raise GeoLiteError(
            "download_failed",
            f"No files were downloaded for scene {scene_id}.",
            http_status=502,
        )
    outcome.files = live_files

    progress(0.8, "registering")
    digest = bundle_digest(outcome)
    registration = register_scene(workspace, roi_id, outcome, digest, sensor)
    register_scene_layers(workspace, registration.scene_row_id, outcome.files, sensor, digest)

    progress(0.9, "overviews")
    _build_overviews(outcome.files)
    progress(1.0, "done")
    return registration
