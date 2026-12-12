"""Deterministic raster analysis services for the GeoAI workspace."""

from __future__ import annotations

import hashlib
import json
import math
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from pyproj import Transformer
from rasterio.mask import mask as raster_mask
from rasterio.warp import transform_bounds, transform_geom

from geomindlite.errors import GeoLiteError


def _safe_path(workspace: Any, raw_path: str | Path) -> Path:
    root = workspace.root.resolve()
    candidate = Path(raw_path)
    if not candidate.is_absolute():
        candidate = root / candidate
    resolved = candidate.resolve()
    if not resolved.is_relative_to(root):
        raise GeoLiteError(
            "path_outside_workspace", "Raster path escapes the workspace.", http_status=403
        )
    if not resolved.is_file():
        raise GeoLiteError("raster_missing", "Raster file is missing.", http_status=404)
    return resolved


def _decode_layer(row: Any) -> dict[str, Any] | None:
    if row is None:
        return None
    item = dict(row)
    item["metadata"] = json.loads(item.get("metadata") or "{}")
    item["style"] = json.loads(item.get("style") or "{}")
    return item


def get_layer(conn: Any, layer_id: str) -> dict[str, Any] | None:
    return _decode_layer(conn.execute("SELECT * FROM layer WHERE id=?", (layer_id,)).fetchone())


def list_layers(conn: Any) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM layer ORDER BY acquired_at DESC, name COLLATE NOCASE"
    ).fetchall()
    return [_decode_layer(row) for row in rows]


def register_scene_layers(
    workspace: Any, scene_row_id: str, files: list[Path], sensor: str, digest: str
) -> list[str]:
    """Register readable GeoTIFF outputs; repeated calls are idempotent."""
    registered: list[dict[str, Any]] = []
    scene = workspace.db.read(
        lambda conn: conn.execute(
            "SELECT scene_date FROM scene WHERE id=?", (scene_row_id,)
        ).fetchone()
    )
    acquired_at = scene["scene_date"] if scene is not None else None
    for path in sorted(files):
        if path.suffix.lower() not in {".tif", ".tiff"} or not path.is_file():
            continue
        try:
            with rasterio.open(path) as src:
                if src.count < 1:
                    continue
                relative = path.resolve().relative_to(workspace.root.resolve()).as_posix()
                source_band = path.stem.lower()
                aliases = {
                    "b02": "blue", "sr_b2": "blue",
                    "b03": "green", "sr_b3": "green",
                    "b04": "red", "sr_b4": "red",
                    "b08": "nir", "sr_b5": "nir",
                    "b8a": "nir08", "b11": "swir1", "b12": "swir2",
                    "sr_b6": "swir1", "sr_b7": "swir2",
                    "sr_b10": "thermal",
                }
                metadata = {
                    "source_band": source_band,
                    "transform": list(src.transform),
                    "bounds": list(src.bounds),
                    "block_shapes": [list(shape) for shape in src.block_shapes],
                }
                registered.append({
                    "id": uuid.uuid4().hex[:16],
                    "name": f"{path.stem} · {acquired_at or scene_row_id}",
                    "source_path": relative,
                    "band": aliases.get(source_band, source_band),
                    "crs": src.crs.to_string() if src.crs else None,
                    "width": src.width,
                    "height": src.height,
                    "dtype": src.dtypes[0],
                    "nodata": src.nodata,
                    "metadata": json.dumps(metadata),
                })
        except (OSError, rasterio.errors.RasterioError, ValueError):
            continue

    def persist(conn: Any) -> list[str]:
        ids: list[str] = []
        for item in registered:
            conn.execute(
                """
                INSERT OR IGNORE INTO layer
                (id,name,kind,source_path,scene_row_id,band,acquired_at,sensor,digest,
                 crs,width,height,dtype,nodata,metadata,style)
                VALUES (?,?, 'raster', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '{}')
                """,
                (
                    item["id"], item["name"], item["source_path"], scene_row_id,
                    item["band"], acquired_at, sensor, digest, item["crs"],
                    item["width"], item["height"], item["dtype"], item["nodata"],
                    item["metadata"],
                ),
            )
            row = conn.execute(
                "SELECT id FROM layer WHERE scene_row_id=? AND source_path=?",
                (scene_row_id, item["source_path"]),
            ).fetchone()
            if row is not None:
                ids.append(row["id"])
        return ids

    return workspace.db.write(persist)


def _roi_geometry(workspace: Any, roi_id: str | None) -> dict[str, Any] | None:
    if roi_id is None:
        return None
    row = workspace.db.read(
        lambda conn: conn.execute("SELECT geometry FROM roi WHERE id=?", (roi_id,)).fetchone()
    )
    if row is None:
        raise GeoLiteError("roi_not_found", "ROI was not found.", http_status=404)
    return json.loads(row["geometry"])


def _layer(workspace: Any, layer_id: str) -> dict[str, Any]:
    item = workspace.db.read(lambda conn: get_layer(conn, layer_id))
    if item is None:
        raise GeoLiteError("layer_not_found", f"Layer {layer_id} was not found.", http_status=404)
    return item


def rename_layer(workspace: Any, layer_id: str, name: str) -> dict[str, Any]:
    clean = name.strip()
    if not clean or len(clean) > 120:
        raise GeoLiteError(
            "invalid_layer_name", "Layer name must be 1–120 characters.", http_status=400
        )

    def persist(conn: Any) -> None:
        cursor = conn.execute("UPDATE layer SET name=? WHERE id=?", (clean, layer_id))
        if cursor.rowcount == 0:
            raise GeoLiteError("layer_not_found", "Layer was not found.", http_status=404)

    workspace.db.write(persist)
    return {"id": layer_id, "name": clean}


def delete_layer(workspace: Any, layer_id: str) -> dict[str, str]:
    def persist(conn: Any) -> None:
        cursor = conn.execute("DELETE FROM layer WHERE id=?", (layer_id,))
        if cursor.rowcount == 0:
            raise GeoLiteError("layer_not_found", "Layer was not found.", http_status=404)

    workspace.db.write(persist)
    return {"deleted": layer_id}


def layer_bounds(workspace: Any, layer_id: str) -> dict[str, Any]:
    layer = _layer(workspace, layer_id)
    path = _safe_path(workspace, layer["source_path"])
    with rasterio.open(path) as src:
        if src.crs is None:
            raise GeoLiteError("missing_crs", "Layer has no CRS.", http_status=422)
        bounds = transform_bounds(src.crs, "EPSG:4326", *src.bounds, densify_pts=21)
    return {"layer_id": layer_id, "bounds": list(bounds)}


def _summary(values: np.ndarray) -> dict[str, Any]:
    finite = values[np.isfinite(values)]
    if not finite.size:
        return {
            "count": 0, "min": None, "max": None, "mean": None, "std": None,
            "p02": None, "p50": None, "p98": None,
        }
    return {
        "count": int(finite.size),
        "min": float(finite.min()),
        "max": float(finite.max()),
        "mean": float(finite.mean()),
        "std": float(finite.std()),
        "p02": float(np.percentile(finite, 2)),
        "p50": float(np.percentile(finite, 50)),
        "p98": float(np.percentile(finite, 98)),
    }


def raster_statistics(
    workspace: Any,
    layer_id: str,
    roi_geometry: dict | None = None,
    *,
    cancel_check: Callable[[], None] | None = None,
) -> dict[str, Any]:
    if cancel_check:
        cancel_check()
    layer = _layer(workspace, layer_id)
    path = _safe_path(workspace, layer["source_path"])
    with rasterio.open(path) as src:
        if roi_geometry is not None:
            if cancel_check:
                cancel_check()
            if src.crs is None:
                raise GeoLiteError(
                    "missing_crs", "Raster has no CRS for ROI statistics.", http_status=422
                )
            projected = transform_geom("EPSG:4326", src.crs, roi_geometry)
            try:
                data, _ = raster_mask(src, [projected], crop=True, filled=False)
                values = np.asarray(data[0].compressed(), dtype=np.float64)
            except ValueError:
                values = np.array([], dtype=np.float64)
            result = _summary(values)
            valid_fraction = None
        else:
            count = 0
            mean = 0.0
            m2 = 0.0
            minimum = math.inf
            maximum = -math.inf
            samples: list[np.ndarray] = []
            total_pixels = src.width * src.height
            stride = max(1, math.ceil(total_pixels / 1_000_000))
            for _, window in src.block_windows(1):
                if cancel_check:
                    cancel_check()
                band = src.read(1, window=window, masked=True)
                values = np.asarray(band.compressed(), dtype=np.float64)
                values = values[np.isfinite(values)]
                if not values.size:
                    continue
                block_count = int(values.size)
                block_mean = float(values.mean())
                block_m2 = float(np.square(values - block_mean).sum())
                delta = block_mean - mean
                combined = count + block_count
                mean += delta * block_count / combined
                m2 += block_m2 + delta * delta * count * block_count / combined
                count = combined
                minimum = min(minimum, float(values.min()))
                maximum = max(maximum, float(values.max()))
                samples.append(values[::stride])
            sample = np.concatenate(samples) if samples else np.array([], dtype=np.float64)
            result = {
                "count": count,
                "min": minimum if count else None,
                "max": maximum if count else None,
                "mean": mean if count else None,
                "std": math.sqrt(m2 / count) if count else None,
                "p02": float(np.percentile(sample, 2)) if sample.size else None,
                "p50": float(np.percentile(sample, 50)) if sample.size else None,
                "p98": float(np.percentile(sample, 98)) if sample.size else None,
            }
            valid_fraction = float(count / total_pixels) if total_pixels else 0.0
    return {
        "layer_id": layer_id,
        **result,
        "valid_fraction": valid_fraction,
        "crs": layer["crs"],
    }


def multi_layer_statistics(
    workspace: Any,
    layer_ids: list[str],
    roi_id: str | None = None,
    *,
    cancel_check: Callable[[], None] | None = None,
) -> dict[str, Any]:
    if not isinstance(layer_ids, list) or not 1 <= len(layer_ids) <= 50:
        raise GeoLiteError("invalid_layers", "Provide 1–50 layer IDs.", http_status=400)
    if len(set(layer_ids)) != len(layer_ids):
        raise GeoLiteError("duplicate_layers", "Layer IDs must be unique.", http_status=400)
    geometry = _roi_geometry(workspace, roi_id)
    results = []
    for layer_id in layer_ids:
        if cancel_check:
            cancel_check()
        results.append(
            raster_statistics(workspace, layer_id, geometry, cancel_check=cancel_check)
        )
    payload = {"results": results, "count": len(results), "roi_id": roi_id}
    payload["analysis_run_id"] = record_analysis_run(
        workspace, "multi-layer-statistics", {"layer_ids": layer_ids, "roi_id": roi_id}, payload
    )
    return payload


def extract_time_series(
    workspace: Any,
    layer_ids: list[str],
    *,
    point: list[float] | None = None,
    roi_id: str | None = None,
    cancel_check: Callable[[], None] | None = None,
) -> dict[str, Any]:
    if not isinstance(layer_ids, list) or not 1 <= len(layer_ids) <= 500:
        raise GeoLiteError("invalid_layers", "Provide 1–500 layer IDs.", http_status=400)
    if point is not None and (
        len(point) != 2 or not all(np.isfinite(value) for value in point)
        or not -180 <= point[0] <= 180 or not -90 <= point[1] <= 90
    ):
        raise GeoLiteError(
            "invalid_point", "Point must be valid WGS84 longitude/latitude.", http_status=400
        )
    if (point is None) == (roi_id is None):
        raise GeoLiteError(
            "invalid_target", "Provide exactly one point or roi_id.", http_status=400
        )
    geometry = _roi_geometry(workspace, roi_id)
    observations: list[dict[str, Any]] = []
    for layer_id in layer_ids:
        if cancel_check:
            cancel_check()
        layer = _layer(workspace, layer_id)
        path = _safe_path(workspace, layer["source_path"])
        with rasterio.open(path) as src:
            if point is not None:
                if src.crs is None:
                    raise GeoLiteError(
                        "missing_crs", "Raster has no CRS for point sampling.", http_status=422
                    )
                transformer = Transformer.from_crs("EPSG:4326", src.crs, always_xy=True)
                x, y = transformer.transform(point[0], point[1])
                sample = next(src.sample([(x, y)], indexes=1, masked=True))
                valid = not np.ma.is_masked(sample) and np.isfinite(float(sample))
                value = float(sample) if valid else None
                valid_pixels = 1 if valid else 0
            else:
                if cancel_check:
                    cancel_check()
                if src.crs is None:
                    raise GeoLiteError(
                        "missing_crs", "Raster has no CRS for ROI time series.", http_status=422
                    )
                projected = transform_geom("EPSG:4326", src.crs, geometry)
                try:
                    data, _ = raster_mask(src, [projected], crop=True, filled=False)
                    values = np.asarray(data[0].compressed(), dtype=np.float64)
                    values = values[np.isfinite(values)]
                except ValueError:
                    values = np.array([], dtype=np.float64)
                value = float(values.mean()) if values.size else None
                valid_pixels = int(values.size)
        observations.append({
            "layer_id": layer_id,
            "date": layer["acquired_at"],
            "sensor": layer["sensor"],
            "band": layer["band"],
            "value": value,
            "valid_pixels": valid_pixels,
        })
    observations.sort(key=lambda item: (item["date"] or "", item["layer_id"]))
    payload = {
        "observations": observations,
        "target": {"point": point, "roi_id": roi_id},
        "missing_observations": sum(item["value"] is None for item in observations),
    }
    payload["analysis_run_id"] = record_analysis_run(
        workspace, "time-series",
        {"layer_ids": layer_ids, "point": point, "roi_id": roi_id}, payload,
    )
    return payload


def _sha256(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            hasher.update(chunk)
    return hasher.hexdigest()


def calculate_index(
    workspace: Any,
    name: str,
    red_layer_id: str,
    nir_layer_id: str,
    blue_layer_id: str | None = None,
    soil_factor: float = 0.5,
    *,
    cancel_check: Callable[[], None] | None = None,
) -> dict[str, Any]:
    name = name.lower()
    if name not in {"ndvi", "savi", "evi"}:
        raise GeoLiteError(
            "unsupported_index", "Supported indices: NDVI, SAVI and EVI.", http_status=400
        )
    if not np.isfinite(soil_factor) or not 0 <= soil_factor <= 1:
        raise GeoLiteError(
            "invalid_soil_factor",
            "soil_factor must be finite and between 0 and 1.", http_status=400
        )
    if name == "evi" and not blue_layer_id:
        raise GeoLiteError("missing_blue_band", "EVI requires a blue band.", http_status=400)
    ids = [red_layer_id, nir_layer_id] + ([blue_layer_id] if blue_layer_id else [])
    layers = [_layer(workspace, layer_id) for layer_id in ids]
    paths = [_safe_path(workspace, layer["source_path"]) for layer in layers]
    sources = [rasterio.open(path) for path in paths]
    output_id = uuid.uuid4().hex[:16]
    output_dir = workspace.root / "analysis"
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"{name}_{output_id}.tif"
    temporary = output_path.with_suffix(".tmp.tif")
    try:
        base = sources[0]
        for src in sources[1:]:
            if (
                src.crs != base.crs or src.transform != base.transform
                or src.width != base.width or src.height != base.height
            ):
                raise GeoLiteError(
                    "grid_mismatch",
                    "Index inputs must have identical CRS, transform, width and height; "
                    "resampling is not implicit.",
                    http_status=422,
                )
        profile = base.profile.copy()
        profile.update(
            driver="GTiff", count=1, dtype="float32", nodata=-9999.0,
            compress="deflate", predictor=3,
        )
        with rasterio.open(temporary, "w", **profile) as dst:
            for _, window in base.block_windows(1):
                if cancel_check:
                    cancel_check()
                bands: list[np.ndarray] = []
                masks: list[np.ndarray] = []
                for src in sources:
                    masked = src.read(1, window=window, masked=True).astype("float32")
                    masks.append(np.ma.getmaskarray(masked))
                    scale = src.scales[0] if src.scales and src.scales[0] is not None else 1.0
                    offset = src.offsets[0] if src.offsets and src.offsets[0] is not None else 0.0
                    scaled = np.asarray(masked.filled(np.nan), dtype=np.float32)
                    bands.append(scaled * scale + offset)
                red, nir = bands[0], bands[1]
                denominator = nir + red
                valid = ~np.logical_or.reduce(masks)
                valid &= np.isfinite(red) & np.isfinite(nir)
                if name == "ndvi":
                    valid &= np.abs(denominator) > 1e-8
                    output = np.divide(nir - red, denominator, out=np.zeros_like(red), where=valid)
                elif name == "savi":
                    denominator = denominator + soil_factor
                    valid &= np.abs(denominator) > 1e-8
                    output = np.divide(
                        (nir - red) * (1.0 + soil_factor), denominator,
                        out=np.zeros_like(red), where=valid,
                    )
                else:
                    blue = bands[2]
                    denominator = nir + 6.0 * red - 7.5 * blue + 1.0
                    valid &= np.isfinite(blue) & ~masks[2] & (np.abs(denominator) > 1e-8)
                    output = np.divide(
                        2.5 * (nir - red), denominator,
                        out=np.zeros_like(red), where=valid,
                    )
                valid &= np.isfinite(output)
                dst.write(np.where(valid, output, -9999.0).astype("float32"), 1, window=window)
        temporary.replace(output_path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        output_path.unlink(missing_ok=True)
        raise
    finally:
        for src in sources:
            src.close()

    digest = _sha256(output_path)
    metadata = {
        "formula": name.upper(),
        "inputs": ids,
        "soil_factor": soil_factor if name == "savi" else None,
        "grid": {
            "crs": layers[0]["crs"],
            "width": layers[0]["width"],
            "height": layers[0]["height"],
        },
    }
    layer = {
        "id": output_id,
        "name": name.upper() + " derived from " + layers[0]["name"],
        "kind": "raster",
        "source_path": output_path.relative_to(workspace.root).as_posix(),
        "scene_row_id": None,
        "band": name,
        "acquired_at": layers[0]["acquired_at"],
        "sensor": layers[0]["sensor"],
        "digest": digest,
        "crs": layers[0]["crs"],
        "width": layers[0]["width"],
        "height": layers[0]["height"],
        "dtype": "float32",
        "nodata": -9999.0,
        "metadata": metadata,
        "style": {
            "renderer": "singleband", "palette": "rdylgn",
            "min": -1, "max": 1, "opacity": 1.0,
        },
    }
    workspace.db.write(lambda conn: conn.execute(
        """
        INSERT INTO layer
        (id,name,kind,source_path,scene_row_id,band,acquired_at,sensor,digest,
         crs,width,height,dtype,nodata,metadata,style)
        VALUES (?,?, 'raster', ?, NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            layer["id"], layer["name"], layer["source_path"], layer["band"],
            layer["acquired_at"], layer["sensor"], layer["digest"], layer["crs"],
            layer["width"], layer["height"], layer["dtype"], layer["nodata"],
            json.dumps(metadata), json.dumps(layer["style"]),
        ),
    ))
    layer["analysis_run_id"] = record_analysis_run(
        workspace, "raster-index",
        {"index": name, "input_layer_ids": ids, "soil_factor": soil_factor},
        {"output_layer_id": output_id, "digest": digest},
    )
    return layer


def update_layer_style(workspace: Any, layer_id: str, style: dict[str, Any]) -> dict[str, Any]:
    allowed = {"renderer", "palette", "min", "max", "opacity", "rgb_bands"}
    if set(style) - allowed:
        raise GeoLiteError(
            "invalid_style", "Style contains unsupported properties.", http_status=400
        )
    renderer = style.get("renderer", "singleband")
    if not isinstance(renderer, str) or renderer not in {"singleband", "rgb"}:
        raise GeoLiteError("invalid_style", "renderer must be singleband or rgb.", http_status=400)
    opacity = style.get("opacity", 1.0)
    if not isinstance(opacity, (int, float)) or not np.isfinite(opacity) or not 0 <= opacity <= 1:
        raise GeoLiteError("invalid_style", "opacity must be between 0 and 1.", http_status=400)
    if renderer == "singleband":
        palette = style.get("palette", "grayscale")
        if not isinstance(palette, str) or palette not in {
            "grayscale", "viridis", "rdylgn", "spectral", "magma"
        }:
            raise GeoLiteError("invalid_style", "Unsupported palette.", http_status=400)
        if "min" in style or "max" in style:
            low, high = style.get("min"), style.get("max")
            if (
                not isinstance(low, (int, float)) or not isinstance(high, (int, float))
                or not np.isfinite(low) or not np.isfinite(high) or low >= high
            ):
                raise GeoLiteError(
                    "invalid_style",
                    "min and max must be finite and min must be less than max.",
                    http_status=400,
                )
        style.pop("rgb_bands", None)
    else:
        bands = style.get("rgb_bands")
        if (
            not isinstance(bands, list) or len(bands) != 3
            or any(not isinstance(band, str) or not band for band in bands)
            or len(set(bands)) != 3
        ):
            raise GeoLiteError(
                "invalid_style", "RGB renderer requires three distinct band names.", http_status=400
            )
        if "min" in style or "max" in style:
            raise GeoLiteError(
                "invalid_style",
                "Per-channel RGB stretch ranges are not supported yet.",
                http_status=400,
            )
        row = workspace.db.read(
            lambda conn: conn.execute(
                "SELECT scene_row_id FROM layer WHERE id=?", (layer_id,)
            ).fetchone()
        )
        if row is None:
            raise GeoLiteError("layer_not_found", "Layer was not found.", http_status=404)
        scene_row_id = row["scene_row_id"]
        if scene_row_id is None:
            raise GeoLiteError(
                "invalid_style", "RGB composites require source scene bands.", http_status=422
            )
        available = workspace.db.read(lambda conn: {
            item["band"] for item in conn.execute(
                "SELECT band FROM layer WHERE scene_row_id=?", (scene_row_id,)
            ).fetchall()
        })
        if not set(bands).issubset(available):
            raise GeoLiteError(
                "invalid_style", "One or more RGB bands are unavailable in this scene.",
                http_status=422,
            )
    encoded = json.dumps(style)
    def persist(conn: Any) -> None:
        cursor = conn.execute("UPDATE layer SET style=? WHERE id=?", (encoded, layer_id))
        if cursor.rowcount == 0:
            raise GeoLiteError("layer_not_found", "Layer was not found.", http_status=404)
    workspace.db.write(persist)
    return {"layer_id": layer_id, "style": style}


def record_analysis_run(
    workspace: Any, kind: str, parameters: dict[str, Any], result: dict[str, Any]
) -> str:
    run_id = uuid.uuid4().hex[:16]
    workspace.db.write(lambda conn: conn.execute(
        "INSERT INTO analysis_run (id,kind,parameters,result) VALUES (?,?,?,?)",
        (run_id, kind, json.dumps(parameters), json.dumps(result, default=str)),
    ))
    return run_id
