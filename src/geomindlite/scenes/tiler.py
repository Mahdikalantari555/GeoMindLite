"""XYZ tile rendering from downloaded scene rasters.

Geographic approach: each web-mercator tile maps to a geographic extent;
we intersect that with the raster's bounds (reprojected to EPSG:3857) and
read the corresponding pixel window. Single band or RGB composite, 2/98
percentile stretch per band, PNG via Pillow, disk cache keyed by scene
digest (audit G-033 lesson). Out-of-range tiles return a transparent 1x1
PNG rather than an error.
"""

from __future__ import annotations

import io
import logging
import math
from pathlib import Path
from typing import Any

import numpy as np

log = logging.getLogger("geomindlite.tiles")

_TILE_SIZE = 256
_EARTH_RADIUS = 6378137.0

# 1x1 transparent PNG
_EMPTY_PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
    "0000000d49444154789c626001000000ffff03000006000557bfabd400000000"
    "49454e44ae426082"
)


def _tile_mercator_bounds(z: int, x: int, y: int) -> tuple[float, float, float, float]:
    """Web-mercator bounds (EPSG:3857 meters) of tile z/x/y as
    (left, bottom, right, top)."""
    n = 2**z
    left = x / n * 2 * math.pi - math.pi
    right = (x + 1) / n * 2 * math.pi - math.pi
    north = math.pi - (y / n) * 2 * math.pi
    south = math.pi - ((y + 1) / n) * 2 * math.pi

    def to_meters(angle: float) -> float:
        return math.tan(math.pi / 4 + angle / 2) * _EARTH_RADIUS

    return (
        left * _EARTH_RADIUS,
        to_meters(south),
        right * _EARTH_RADIUS,
        to_meters(north),
    )


def _raster_bounds_3857(dataset: Any) -> tuple[float, float, float, float]:
    from rasterio.warp import transform_bounds

    left, bottom, right, top = dataset.bounds
    return tuple(
        transform_bounds(dataset.crs, "EPSG:3857", left, bottom, right, top, densify_pts=21)
    )


def _window_for_tile(dataset: Any, z: int, x: int, y: int) -> Any:
    """Pixel window of the raster covering the tile, or None when disjoint."""
    import rasterio
    from rasterio.warp import transform as transform_xy

    tile_l, tile_b, tile_r, tile_t = _tile_mercator_bounds(z, x, y)
    ras_l, ras_b, ras_r, ras_t = _raster_bounds_3857(dataset)
    west = max(tile_l, ras_l)
    south = max(tile_b, ras_b)
    east = min(tile_r, ras_r)
    north = min(tile_t, ras_t)
    if west >= east or south >= north:
        return None

    # intersection corners back into the raster's own CRS
    xs = [west, east, east, west]
    ys = [south, south, north, north]
    rx, ry = transform_xy("EPSG:3857", dataset.crs, xs, ys)
    geo = (min(rx), min(ry), max(rx), max(ry))
    return rasterio.windows.from_bounds(*geo, transform=dataset.transform)


def _stretch(band: np.ndarray) -> np.ndarray:
    """2/98 percentile stretch to 0-255 (ignores zero/nodata fill)."""
    valid = band[band > 0]
    if valid.size == 0:
        return np.zeros(band.shape, dtype=np.uint8)
    low, high = np.percentile(valid, (2, 98))
    if high <= low:
        return np.zeros(band.shape, dtype=np.uint8)
    scaled = (band.astype(np.float32) - low) / (high - low) * 255.0
    return np.clip(scaled, 0, 255).astype(np.uint8)


def _read_window(dataset: Any, window: Any) -> np.ndarray:
    """Read one band resampled to tile size; fill outside data with 0."""
    data = dataset.read(
        1,
        window=window,
        boundless=True,
        fill_value=0,
        out_shape=(_TILE_SIZE, _TILE_SIZE),
    )
    return np.asarray(data, dtype=np.float32)


def render_tile(
    band_paths: list[Path],
    z: int,
    x: int,
    y: int,
    *,
    cache_dir: Path | None = None,
    cache_key: str | None = None,
) -> bytes:
    """Render one XYZ tile as PNG bytes (transparent when out of range)."""
    cache_path: Path | None = None
    if cache_dir is not None and cache_key:
        tag = "-".join(p.stem for p in band_paths)
        cache_path = cache_dir / cache_key[:12] / f"{z}-{x}-{y}-{tag}.png"
        if cache_path.is_file():
            return cache_path.read_bytes()

    windows: list[np.ndarray] = []
    for path in band_paths:
        try:
            import rasterio

            with rasterio.open(path) as dataset:
                window = _window_for_tile(dataset, z, x, y)
                if window is None:
                    return _EMPTY_PNG
                windows.append(_read_window(dataset, window))
        except OSError as exc:
            log.warning("tile read failed: %r", exc)
            raise

    if len(windows) == 1:
        grey = _stretch(windows[0])
        rgb = np.stack([grey, grey, grey], axis=-1)
    else:
        rgb = np.stack([_stretch(band) for band in windows[:3]], axis=-1)

    png = _encode_png(rgb)
    if cache_path is not None:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_bytes(png)
    return png


def _encode_png(rgb: np.ndarray) -> bytes:
    from PIL import Image

    buffer = io.BytesIO()
    Image.fromarray(np.ascontiguousarray(rgb), mode="RGB").save(buffer, format="PNG")
    return buffer.getvalue()
