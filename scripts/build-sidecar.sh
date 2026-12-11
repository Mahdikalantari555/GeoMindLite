#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

uv run --with pyinstaller pyinstaller \
  --clean \
  --noconfirm \
  --onedir \
  --name geomindlite-sidecar \
  --paths src \
  --paths vendor/GeoDataEngine \
  --hidden-import data_engine \
  --collect-all data_engine \
  --collect-all uvicorn \
  --collect-all rasterio \
  --collect-all pyproj \
  --collect-all shapely \
  --collect-all PIL \
  --collect-all scipy \
  --collect-all sqlite_vec \
  --collect-all rioxarray \
  --collect-all xarray \
  --collect-all zarr \
  --distpath dist/sidecar \
  --workpath .pyinstaller-build \
  src/geomindlite/server/sidecar.py
