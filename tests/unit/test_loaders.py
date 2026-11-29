"""Loaders + chunkers: formats, locators, error codes."""

from __future__ import annotations

from pathlib import Path

import pytest

from geomindlite.errors import GeoLiteError
from geomindlite.ingest.chunkers import chunk_plain
from geomindlite.ingest.loaders import load_segments


def test_markdown_headings(tmp_path: Path) -> None:
    doc = tmp_path / "report.md"
    doc.write_text(
        "# Farm Report\n\nIntro paragraph about the farm.\n\n"
        "## NDVI\n\nNDVI stayed above 0.6.\n\n## Irrigation\n\nWater usage dropped."
    )
    drafts, mime = load_segments(doc)
    assert mime == "text/plain"
    headings = [d for d in drafts if d.segment_type == "heading"]
    assert any("# Farm Report" in d.text for d in headings)
    paths = [d.locator.get("heading_path", "") for d in drafts]
    assert any("NDVI" in p for p in paths)


def test_plain_text_windows(tmp_path: Path) -> None:
    doc = tmp_path / "notes.txt"
    doc.write_text("\n\n".join(f"Paragraph {i} " + "x" * 90 for i in range(16)))
    drafts = chunk_plain(doc.read_text())
    assert len(drafts) >= 2
    assert all(len(d.text) <= 1250 for d in drafts)
    # overlap: the last paragraph of window N-1 recurs in window N
    last_para = drafts[0].text.split("\n\n")[-1]
    assert last_para in drafts[1].text


def test_geojson_features(tmp_path: Path) -> None:
    doc = tmp_path / "parcels.geojson"
    doc.write_text(
        '{"type": "FeatureCollection", "features": ['
        '{"type": "Feature", "geometry": {"type": "Point", "coordinates": [1, 2]},'
        ' "properties": {"crop": "sugarcane", "zone": "A"}},'
        '{"type": "Feature", "geometry": {"type": "Point", "coordinates": [3, 4]},'
        ' "properties": {"crop": "wheat", "zone": "B"}}]}'
    )
    drafts, mime = load_segments(doc)
    assert mime == "application/geo+json"
    assert len(drafts) == 2
    assert '"crop": "sugarcane"' in drafts[0].text
    assert drafts[0].locator == {"feature": 0}
    assert drafts[0].metadata["geometry_type"] == "Point"


def test_geotiff_metadata(tmp_path: Path) -> None:
    pytest.importorskip("rasterio")
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin

    doc = tmp_path / "scene.tif"
    with rasterio.open(
        doc,
        "w",
        driver="GTiff",
        height=10,
        width=10,
        count=1,
        dtype="uint8",
        crs="EPSG:32633",
        transform=from_origin(500000, 5000000, 10, 10),
    ) as dst:
        dst.write(np.zeros((1, 10, 10), dtype="uint8"))
    drafts, mime = load_segments(doc)
    assert mime == "image/tiff"
    assert len(drafts) == 1
    assert drafts[0].segment_type == "metadata"
    assert drafts[0].metadata["raster_profile"]["count"] == 1
    assert "32633" in drafts[0].text


def test_pdf_pages(tmp_path: Path) -> None:
    pytest.importorskip("pymupdf")
    import pymupdf

    doc = tmp_path / "paper.pdf"
    pdf = pymupdf.open()
    for page_number in range(2):
        page = pdf.new_page()
        page.insert_text(
            (72, 72),
            f"Page {page_number + 1} discusses sugarcane stress indicators. "
            + "filler " * 60,
        )
    pdf.save(doc)
    pdf.close()

    drafts, mime = load_segments(doc)
    assert mime == "application/pdf"
    pages = {d.locator.get("page") for d in drafts}
    assert pages == {1, 2}


def _code_of(exc_info) -> str:
    return exc_info.value.code


def test_unknown_format_rejected(tmp_path: Path) -> None:
    doc = tmp_path / "blob.bin"
    doc.write_bytes(b"\x00\x01")
    with pytest.raises(GeoLiteError) as exc_info:
        load_segments(doc)
    assert exc_info.value.code == "unsupported_format"


def test_corrupt_pdf_fails(tmp_path: Path) -> None:
    doc = tmp_path / "broken.pdf"
    doc.write_bytes(b"not a pdf at all")
    with pytest.raises(GeoLiteError) as exc_info:
        load_segments(doc)
    assert exc_info.value.code == "parse_failed"


def test_scanned_pdf_zero_text_fails(tmp_path: Path) -> None:
    pytest.importorskip("pymupdf")
    import pymupdf

    doc = tmp_path / "scan.pdf"
    pdf = pymupdf.open()
    pdf.new_page()  # empty page — no text
    pdf.save(doc)
    pdf.close()
    with pytest.raises(GeoLiteError) as exc_info:
        load_segments(doc)
    assert exc_info.value.code == "parse_failed"


def test_empty_text_file_fails(tmp_path: Path) -> None:
    doc = tmp_path / "empty.txt"
    doc.write_text("   \n\n  ")
    with pytest.raises(GeoLiteError) as exc_info:
        load_segments(doc)
    assert exc_info.value.code == "parse_failed"
