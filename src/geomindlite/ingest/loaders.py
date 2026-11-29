"""Format loaders: extension → SegmentDraft list (document-ingest spec).

Loaders are pure functions (path → drafts) so tests need no mocking.
Heavy imports (pymupdf, geopandas, rasterio) are function-local.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from geomindlite.errors import GeoLiteError

PARSER_VERSION = "gml-ingest-1"

TEXT_EXTENSIONS = {
    ".md",
    ".markdown",
    ".txt",
    ".rst",
    ".py",
    ".ts",
    ".tsx",
    ".js",
    ".json",
    ".yaml",
    ".yml",
    ".toml",
    ".cfg",
    ".ini",
    ".sh",
    ".sql",
    ".css",
    ".html",
    ".xml",
    ".csv",
}
CODE_EXTENSIONS = {".py", ".ts", ".tsx", ".js", ".sh", ".sql", ".css"}


@dataclass
class SegmentDraft:
    text: str
    segment_type: str
    locator: dict = field(default_factory=dict)
    metadata: dict = field(default_factory=dict)


def load_segments(path: Path) -> tuple[list[SegmentDraft], str]:
    """Parse a file into segment drafts.

    Returns (drafts, mime_type). Raises GeoLiteError with stable codes:
    ``unsupported_format`` / ``parse_failed``.
    """
    suffix = path.suffix.lower()
    if suffix in {".pdf"}:
        return _load_pdf(path), "application/pdf"
    if suffix == ".geojson":
        return _load_geojson(path), "application/geo+json"
    if suffix == ".shp":
        return _load_shapefile(path), "application/vnd.shp"
    if suffix in {".tif", ".tiff"}:
        return _load_geotiff(path), "image/tiff"
    if suffix in TEXT_EXTENSIONS:
        kind = "code_unit" if suffix in CODE_EXTENSIONS else "paragraph"
        return _load_text(path, kind), "text/plain"
    raise GeoLiteError(
        "unsupported_format",
        f"No parser for '{suffix}' files.",
        http_status=400,
    )


# -- loaders ------------------------------------------------------------------


def _load_text(path: Path, kind: str) -> list[SegmentDraft]:
    from geomindlite.ingest.chunkers import chunk_plain, split_markdown

    text = path.read_text(encoding="utf-8", errors="strict")
    if not text.strip():
        raise GeoLiteError(
            "parse_failed", f"{path.name}: empty text file", http_status=400
        )
    if path.suffix.lower() in {".md", ".markdown"}:
        return split_markdown(text)
    drafts = chunk_plain(text)
    for draft in drafts:
        draft.segment_type = kind
    return drafts


def _load_pdf(path: Path) -> list[SegmentDraft]:
    from geomindlite.ingest.chunkers import chunk_plain

    try:
        import pymupdf

        doc = pymupdf.open(path)
    except Exception as exc:
        raise GeoLiteError(
            "parse_failed", f"{path.name}: unreadable PDF ({exc})", http_status=400
        ) from exc
    drafts: list[SegmentDraft] = []
    try:
        for page_number, page in enumerate(doc, start=1):
            page_text = page.get_text("text").strip()
            if not page_text:
                continue
            for chunk in chunk_plain(page_text):
                chunk.locator["page"] = page_number
                drafts.append(chunk)
    finally:
        doc.close()
    if not drafts:
        raise GeoLiteError(
            "parse_failed",
            f"{path.name}: no extractable text (scanned PDF? OCR is not "
            "available in v1).",
            http_status=400,
        )
    return drafts


def _load_geojson(path: Path) -> list[SegmentDraft]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise GeoLiteError(
            "parse_failed", f"{path.name}: invalid GeoJSON ({exc})", http_status=400
        ) from exc
    features = payload.get("features", [])
    drafts: list[SegmentDraft] = []
    for index, feature in enumerate(features):
        properties = feature.get("properties") or {}
        geometry = feature.get("geometry")
        text = json.dumps(properties, ensure_ascii=False, indent=1, sort_keys=True)
        if not text.strip():
            continue
        drafts.append(
            SegmentDraft(
                text=text,
                segment_type="cell",
                locator={"feature": index},
                metadata={
                    "geometry_type": (geometry or {}).get("type"),
                },
            )
        )
    if not drafts:
        raise GeoLiteError(
            "parse_failed", f"{path.name}: no features", http_status=400
        )
    return drafts


def _load_shapefile(path: Path) -> list[SegmentDraft]:
    try:
        import geopandas as gpd

        frame = gpd.read_file(path)
    except Exception as exc:
        raise GeoLiteError(
            "parse_failed", f"{path.name}: unreadable shapefile ({exc})", http_status=400
        ) from exc
    drafts: list[SegmentDraft] = []
    properties = frame.drop(columns=frame.geometry.name)
    for index, row in properties.iterrows():
        record = {
            key: (value.item() if hasattr(value, "item") else value)
            for key, value in row.items()
        }
        text = json.dumps(
            record, ensure_ascii=False, indent=1, sort_keys=True, default=str
        )
        drafts.append(
            SegmentDraft(
                text=text,
                segment_type="cell",
                locator={"feature": int(index)},
                metadata={"geometry_wkt": str(frame.geometry.iloc[index])[:500]},
            )
        )
    if not drafts:
        raise GeoLiteError(
            "parse_failed", f"{path.name}: empty shapefile", http_status=400
        )
    return drafts


def _load_geotiff(path: Path) -> list[SegmentDraft]:
    try:
        import rasterio

        dataset = rasterio.open(path)
    except Exception as exc:
        raise GeoLiteError(
            "parse_failed", f"{path.name}: unreadable GeoTIFF ({exc})", http_status=400
        ) from exc
    with dataset:
        summary = {
            "width": dataset.width,
            "height": dataset.height,
            "count": dataset.count,
            "dtype": dataset.dtypes[0] if dataset.dtypes else None,
            "crs": str(dataset.crs),
            "bounds": [round(v, 6) for v in dataset.bounds],
            "nodata": dataset.nodata,
        }
    text = json.dumps(summary, indent=1, sort_keys=True)
    return [
        SegmentDraft(
            text=text,
            segment_type="metadata",
            locator={"raster": 1},
            metadata={"raster_profile": summary},
        )
    ]
