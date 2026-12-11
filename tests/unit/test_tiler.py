from __future__ import annotations

import pytest
from rasterio.warp import transform

from geomindlite.scenes.tiler import _tile_mercator_bounds


def test_xyz_tile_bounds_use_inverse_mercator_latitudes() -> None:
    left, bottom, right, top = _tile_mercator_bounds(4, 8, 5)
    _, latitudes = transform(
        "EPSG:3857", "EPSG:4326", [left, left], [bottom, top]
    )
    assert left == pytest.approx(0.0)
    assert right == pytest.approx(2_504_688.5428486555)
    assert latitudes[0] == pytest.approx(40.9798980696, abs=1e-6)
    assert latitudes[1] == pytest.approx(55.7765730187, abs=1e-6)
