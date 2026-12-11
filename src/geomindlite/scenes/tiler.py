"""XYZ raster tile rendering with transparent NoData and persisted symbology."""

from __future__ import annotations

import io
import logging
import math
from pathlib import Path
from typing import Any

import numpy as np
import rasterio

log = logging.getLogger("geomindlite.tiles")

_TILE_SIZE = 256
_EARTH_RADIUS = 6378137.0
_EMPTY_PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
    "0000000d49444154789c626001000000ffff03000006000557bfabd400000000"
    "49454e44ae426082"
)

_PALETTES = {
    "viridis": [(68, 1, 84), (59, 82, 139), (33, 145, 140), (94, 201, 98), (253, 231, 37)],
    "rdylgn": [(165, 0, 38), (244, 109, 67), (255, 255, 191), (166, 217, 106), (0, 104, 55)],
    "spectral": [(158, 1, 66), (244, 109, 67), (255, 255, 191), (102, 194, 165), (94, 79, 162)],
    "magma": [(0, 0, 4), (81, 18, 124), (183, 55, 121), (252, 137, 97), (252, 253, 191)],
}


def _tile_mercator_bounds(z: int, x: int, y: int) -> tuple[float, float, float, float]:
    n = 2**z
    left = x / n * 2 * math.pi - math.pi
    right = (x + 1) / n * 2 * math.pi - math.pi
    north_angle = math.pi - (y / n) * 2 * math.pi
    south_angle = math.pi - ((y + 1) / n) * 2 * math.pi
    # XYZ tile coordinates are inverse-Mercator angles, not latitudes.
    north = math.atan(math.sinh(north_angle))
    south = math.atan(math.sinh(south_angle))

    def to_meters(latitude: float) -> float:
        return math.log(math.tan(math.pi / 4 + latitude / 2)) * _EARTH_RADIUS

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
    import rasterio.windows
    from rasterio.warp import transform as transform_xy

    tile_l, tile_b, tile_r, tile_t = _tile_mercator_bounds(z, x, y)
    ras_l, ras_b, ras_r, ras_t = _raster_bounds_3857(dataset)
    west, south = max(tile_l, ras_l), max(tile_b, ras_b)
    east, north = min(tile_r, ras_r), min(tile_t, ras_t)
    if west >= east or south >= north:
        return None
    xs = [west, east, east, west]
    ys = [south, south, north, north]
    rx, ry = transform_xy("EPSG:3857", dataset.crs, xs, ys)
    geo = (min(rx), min(ry), max(rx), max(ry))
    return rasterio.windows.from_bounds(*geo, transform=dataset.transform)


def _stretch(
    band: np.ndarray, low: float | None = None, high: float | None = None
) -> np.ndarray:
    valid = band[np.isfinite(band)]
    if not valid.size:
        return np.zeros(band.shape, dtype=np.uint8)
    if low is None:
        low = float(np.percentile(valid, 2))
    if high is None:
        high = float(np.percentile(valid, 98))
    if high <= low:
        return np.zeros(band.shape, dtype=np.uint8)
    scaled = (np.nan_to_num(band, nan=low).astype(np.float32) - low) / (high - low) * 255.0
    return np.clip(scaled, 0, 255).astype(np.uint8)


def _colorize(grey: np.ndarray, palette: str) -> np.ndarray:
    if palette == "grayscale":
        return np.stack([grey, grey, grey], axis=-1)
    stops = np.asarray(_PALETTES.get(palette, _PALETTES["viridis"]), dtype=np.float32)
    positions = np.linspace(0, 255, len(stops))
    values = np.arange(256)
    lut = np.stack(
        [np.interp(values, positions, stops[:, channel]) for channel in range(3)],
        axis=-1,
    ).astype(np.uint8)
    return lut[grey]


def _read_window(dataset: Any, window: Any) -> tuple[np.ndarray, np.ndarray]:
    masked = dataset.read(
        1, window=window, boundless=True, fill_value=0,
        out_shape=(_TILE_SIZE, _TILE_SIZE), masked=True,
    )
    mask = np.ma.getmaskarray(masked)
    # Cast before filling: integer raster masks cannot represent NaN.
    data = np.asarray(masked.astype(np.float32).filled(np.nan), dtype=np.float32)
    return data, mask | ~np.isfinite(data)


def render_tile(
    band_paths: list[Path],
    z: int,
    x: int,
    y: int,
    *,
    cache_dir: Path | None = None,
    cache_key: str | None = None,
    style: dict[str, Any] | None = None,
) -> bytes:
    style = style or {}
    cache_path: Path | None = None
    if cache_dir is not None and cache_key:
        tag = "-".join(path.stem for path in band_paths)
        cache_path = cache_dir / cache_key[:12] / f"{z}-{x}-{y}-{tag}.png"
        if cache_path.is_file():
            return cache_path.read_bytes()

    bands: list[np.ndarray] = []
    masks: list[np.ndarray] = []
    for path in band_paths:
        try:
            with rasterio.open(path) as dataset:
                window = _window_for_tile(dataset, z, x, y)
                if window is None:
                    return _EMPTY_PNG
                values, mask = _read_window(dataset, window)
                bands.append(values)
                masks.append(mask)
        except (OSError, rasterio.errors.RasterioError) as exc:
            log.warning("tile read failed: %r", exc)
            raise

    if len(bands) == 1:
        grey = _stretch(bands[0], style.get("min"), style.get("max"))
        rgb = _colorize(grey, style.get("palette", "grayscale"))
    elif len(bands) >= 3:
        rgb = np.stack([_stretch(band) for band in bands[:3]], axis=-1)
    else:
        return _EMPTY_PNG

    valid = ~np.logical_or.reduce(masks)
    opacity = float(style.get("opacity", 1.0))
    alpha = np.where(valid, round(255 * opacity), 0).astype(np.uint8)
    png = _encode_png(rgb, alpha)
    if cache_path is not None:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_bytes(png)
    return png


def _encode_png(rgb: np.ndarray, alpha: np.ndarray) -> bytes:
    from PIL import Image

    rgba = np.dstack((rgb, alpha))
    buffer = io.BytesIO()
    Image.fromarray(np.ascontiguousarray(rgba), mode="RGBA").save(buffer, format="PNG")
    return buffer.getvalue()
