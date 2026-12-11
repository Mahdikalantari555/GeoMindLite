"""GeoDataEngine adapter seam (scene-acquisition spec).

The ONLY module in GeoMindLite that imports `data_engine` (AGENTS.md
invariant 8). The submodule is never edited; upstream defects are mapped
to stable codes here. Tests inject a FakeAdapter — nothing in this module
runs without explicit live use.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from geomindlite.errors import GeoLiteError

log = logging.getLogger("geomindlite.scenes")

SENSORS: dict[str, str] = {
    "landsat": "PlanetaryComputerLandsatFetcher",
    "sentinel-2": "SentinelPlanetaryComputerFetcher",
    "sentinel-1": "Sentinel1PlanetaryComputerFetcher",
    "sentinel-1-rtc": "Sentinel1RtcPlanetaryComputerFetcher",
    "hls-l30": "HLSL30Fetcher",
    "hls-s30": "HLSS30Fetcher",
}


@dataclass
class SceneInfo:
    scene_id: str
    date: str | None = None
    cloud_cover: float | None = None
    sensor: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class DownloadOutcome:
    scene_id: str
    directory: Path
    files: list[Path] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


class SceneAdapter(Protocol):
    """What the gateway needs from an acquisition engine."""

    def search(
        self, roi_geometry: dict, date_range: tuple[str, str]
    ) -> list[SceneInfo]: ...

    def download(
        self,
        roi_geometry: dict,
        date_range: tuple[str, str],
        output_dir: Path,
        *,
        selected_ids: list[str] | None = None,
        on_progress: Any | None = None,
    ) -> list[DownloadOutcome]: ...


def _upstream() -> Any:
    """Lazy data_engine import (keeps matplotlib out of gateway boot)."""
    from data_engine import io as de_io

    return de_io


def _scene_info(raw: dict, sensor: str) -> SceneInfo:
    return SceneInfo(
        scene_id=str(raw.get("scene_id") or raw.get("id") or ""),
        date=str(raw.get("date")) if raw.get("date") else None,
        cloud_cover=(
            float(raw["cloud_cover"]) if raw.get("cloud_cover") is not None else None
        ),
        sensor=sensor,
        metadata=raw,
    )


def _scene_outcome(raw: dict, sensor: str) -> DownloadOutcome:
    directory = Path(str(raw.get("output_dir") or raw.get("directory") or ""))
    files_raw = raw.get("files") or raw.get("band_files") or []
    if isinstance(files_raw, dict):
        files = [Path(str(v)) for v in files_raw.values()]
    else:
        files = [Path(str(p)) for p in files_raw]
    return DownloadOutcome(
        scene_id=str(raw.get("scene_id") or ""),
        directory=directory,
        files=files,
        metadata=_jsonable(raw),
    )


def _jsonable(value: Any) -> Any:
    """Coerce upstream payloads (which contain Path objects) to JSON-safe."""
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, Path):
        return str(value)
    return value


class GeoDataEngineAdapter:
    """Adapter bound to one sensor via the submodule's fetcher classes."""

    def __init__(self, sensor: str, cache_dir: Path | None = None) -> None:
        self.sensor = sensor
        self._cache_dir = cache_dir

    def _make(self) -> Any:
        io = _upstream()
        cls_name = SENSORS[self.sensor]
        cls = getattr(io, cls_name)
        return cls(cache_dir=str(self._cache_dir) if self._cache_dir else None)

    def search(
        self, roi_geometry: dict, date_range: tuple[str, str]
    ) -> list[SceneInfo]:
        fetcher = self._make()
        try:
            raw = fetcher.search_scenes(roi_geometry, date_range)
        except Exception as exc:
            log.warning("scene search failed: %r", exc)
            raise GeoLiteError(
                "search_failed",
                "Scene search failed upstream.",
                http_status=502,
            ) from exc
        return [_scene_info(item, self.sensor) for item in raw or []]

    def download(
        self,
        roi_geometry: dict,
        date_range: tuple[str, str],
        output_dir: Path,
        *,
        selected_ids: list[str] | None = None,
        on_progress: Any | None = None,
    ) -> list[DownloadOutcome]:
        fetcher = self._make()
        output_dir.mkdir(parents=True, exist_ok=True)
        try:
            raw = fetcher.fetch_scenes(
                roi_geometry,
                date_range,
                str(output_dir),
                selected_ids=selected_ids,
                min_coverage_ratio=0.55,
            )
        except Exception as exc:
            log.warning("scene download failed: %r", exc)
            raise GeoLiteError(
                "download_failed",
                "Scene download failed upstream.",
                http_status=502,
            ) from exc
        return [_scene_outcome(item, self.sensor) for item in raw or []]


class FakeAdapter:
    """Offline adapter for tests: tiny synthetic GeoTIFFs, deterministic."""

    def __init__(self, sensor: str = "landsat", *, scenes: int = 2) -> None:
        self.sensor = sensor
        self._scenes = scenes
        self.downloads: list[str] = []

    def search(
        self, roi_geometry: dict, date_range: tuple[str, str]
    ) -> list[SceneInfo]:
        out: list[SceneInfo] = []
        for index in range(self._scenes):
            out.append(
                SceneInfo(
                    scene_id=f"{self.sensor}-fake-{index:03d}",
                    date=f"2024-06-{10 + index:02d}",
                    cloud_cover=float(index * 10),
                    sensor=self.sensor,
                )
            )
        return out

    def download(
        self,
        roi_geometry: dict,
        date_range: tuple[str, str],
        output_dir: Path,
        *,
        selected_ids: list[str] | None = None,
        on_progress: Any | None = None,
    ) -> list[DownloadOutcome]:
        import numpy as np
        import rasterio
        from rasterio.transform import from_origin

        outcomes: list[DownloadOutcome] = []
        ids = selected_ids or [s.scene_id for s in self.search(roi_geometry, date_range)]
        for scene_id in ids:
            directory = output_dir / scene_id
            directory.mkdir(parents=True, exist_ok=True)
            files: list[Path] = []
            for band in ("red", "green", "blue", "nir"):
                path = directory / f"{band}.tif"
                rng = np.random.default_rng(abs(hash((scene_id, band))) % (2**32))
                data = rng.integers(0, 255, (256, 256), dtype=np.uint16)
                with rasterio.open(
                    path,
                    "w",
                    driver="GTiff",
                    height=256,
                    width=256,
                    count=1,
                    dtype="uint16",
                    crs="EPSG:32633",
                    transform=from_origin(500000, 5000000, 10, 10),
                ) as dst:
                    dst.write(data, 1)
                files.append(path)
            self.downloads.append(scene_id)
            outcomes.append(
                DownloadOutcome(
                    scene_id=scene_id,
                    directory=directory,
                    files=files,
                    metadata={"fake": True},
                )
            )
        return outcomes


def build_adapter(sensor: str, cache_dir: Path | None = None) -> SceneAdapter:
    """Resolve a sensor to its adapter. Tests inject FakeAdapter directly."""
    if sensor not in SENSORS:
        raise GeoLiteError(
            "unsupported_sensor",
            f"Unknown sensor '{sensor}'. Supported: {sorted(SENSORS)}.",
            http_status=400,
        )
    return GeoDataEngineAdapter(sensor, cache_dir)


__all__ = [
    "DownloadOutcome",
    "FakeAdapter",
    "GeoDataEngineAdapter",
    "SceneAdapter",
    "SceneInfo",
    "SENSORS",
    "build_adapter",
]
