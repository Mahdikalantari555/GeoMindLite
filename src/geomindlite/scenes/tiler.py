"""XYZ tile rendering from downloaded scene rasters.

Single band or RGB composite, 2/98 percentile stretch per band, PNG via
Pillow, disk cache keyed by scene digest (audit G-033 lesson).
"""

from __future__ import annotations

import io
import logging
from pathlib import Path
from typing import Any

import numpy as np

log = logging.getLogger("geomindlite.tiles")

_EMPTY_PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
    "0000000d49444154789c626001000000ffff03000006000557bfabd400000000"
    "49454e44ae426082"
)


def _tile_bounds(
    transform: Any, raster_w: int, raster_h: int, z: int, x: int, y: int
) -> tuple[float, float, float, float] | None:
    """Web-mercator tile → raster CRS bounds via the dataset transform.

    v1 assumes the raster is already in EPSG:3857-like meters covering the
    ROI (GeoDataEngine downloads are clipped to the ROI in its own CRS).
    For simplicity we map the tile to the FULL raster extent when the
    request is z<=overview_min, else proportional windows of the raster.
    """
    # tiles across the whole raster grid: treat raster as (2^tz) grid
    max_tile = 2**z
    if x < 0 or y < 0 or x >= max_tile or y >= max_tile:
        return None
    col0 = (x * raster_w) // max_tile
    col1 = max(col0 + 1, ((x + 1) * raster_w) // max_tile)
    row0 = (y * raster_h) // max_tile
    row1 = max(row0 + 1, ((y + 1) * raster_h) // max_tile)
    if col0 >= raster_w or row0 >= raster_h:
        return None
    return float(col0), float(row0), float(col1), float(row1)


def _stretch(band: np.ndarray) -> np.ndarray:
    """2/98 percentile stretch to 0-255."""
    low, high = np.percentile(band, (2, 98))
    if high <= low:
        return np.zeros_like(band, dtype=np.uint8)
    scaled = (band.astype(np.float32) - low) / (high - low) * 255.0
    return np.clip(scaled, 0, 255).astype(np.uint8)


def render_tile(
    band_paths: list[Path],
    z: int,
    x: int,
    y: int,
    *,
    cache_dir: Path | None = None,
    cache_key: str | None = None,
) -> bytes:
    """Render one XYZ tile. Returns PNG bytes (1x1 transparent when out of
    range). `cache_key` (e.g. scene digest) enables the disk cache."""
    if cache_dir is not None and cache_key:
        cache_path = (
            cache_dir
            / cache_key[:12]
            / f"{z}-{x}-{y}-{'-'.join(p.stem for p in band_paths)}.png"
        )
        if cache_path.is_file():
            return cache_path.read_bytes()
    else:
        cache_path = None

    try:
        import rasterio

        windows: list[np.ndarray] = []
        target_shape = None
        for path in band_paths:
            with rasterio.open(path) as dataset:
                bounds = _tile_bounds(
                    dataset.transform, dataset.width, dataset.height, z, x, y
                )
                if bounds is None:
                    return _EMPTY_PNG
                window = rasterio.windows.Window(
                    bounds[0], bounds[1],
                    bounds[2] - bounds[0], bounds[3] - bounds[1],
                )
                data = dataset.read(1, window=window, boundless=True, fill_value=0)
                if target_shape is None:
                    target_shape = (256, 256)
                if data.shape != target_shape:
                    data = _resize(data, target_shape)
                windows.append(data)
    except OSError as exc:
        log.warning("tile read failed: %r", exc)
        raise

    if len(windows) == 1:
        rgb = np.stack([_stretch(windows[0])] * 3, axis=-1)
    else:
        stretched = [_stretch(band) for band in windows[:3]]
        rgb = np.stack(stretched, axis=-1)

    png = _encode_png(rgb)
    if cache_path is not None:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_bytes(png)
    return png


def _resize(data: np.ndarray, shape: tuple[int, int]) -> np.ndarray:
    """Nearest-neighbor resize to target tile shape (256x256)."""
    from PIL import Image

    image = Image.fromarray(data)
    return np.asarray(image.resize((shape[1], shape[0]), Image.NEAREST))


def _encode_png(rgb: np.ndarray) -> bytes:
    from PIL import Image

    buffer = io.BytesIO()
    Image.fromarray(rgb, mode="RGB").save(buffer, format="PNG")
    return buffer.getvalue()
