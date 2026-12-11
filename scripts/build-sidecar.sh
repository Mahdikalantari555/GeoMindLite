#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

# Pyogrio's manylinux wheel stores GDAL and its native dependencies in the
# sibling pyogrio.libs directory. PyInstaller's package collection does not
# reliably collect this wheel-level directory, but AppImage's linuxdeploy
# needs libgdal beside the frozen pyogrio extension to resolve its DT_NEEDED.
PYOGRIO_LIBS_DIR="$(uv run python -c 'from pathlib import Path; import pyogrio; print(Path(pyogrio.__file__).resolve().parent.parent / "pyogrio.libs")')"
if [[ ! -d "$PYOGRIO_LIBS_DIR" ]]; then
  echo "Expected pyogrio wheel libraries at $PYOGRIO_LIBS_DIR" >&2
  exit 1
fi

PYINSTALLER_ARGS=(
  --clean
  --noconfirm
  --onedir
  --name geomindlite-sidecar
  --paths src
  --paths vendor/GeoDataEngine
  --hidden-import data_engine
  --collect-all data_engine
  --collect-all uvicorn
  --collect-all rasterio
  --collect-all pyproj
  --collect-all pyogrio
  --collect-all shapely
  --collect-all PIL
  --collect-all scipy
  --collect-all sqlite_vec
  --collect-all rioxarray
  --collect-all xarray
  --collect-all zarr
  --distpath dist/sidecar
  --workpath .pyinstaller-build
)

while IFS= read -r -d '' library; do
  PYINSTALLER_ARGS+=(--add-binary "$library:pyogrio.libs")
done < <(find "$PYOGRIO_LIBS_DIR" -maxdepth 1 -type f \\( -name '*.so' -o -name '*.so.*' \\) -print0 | sort -z)

if [[ "${#PYINSTALLER_ARGS[@]}" -eq 0 ]] || ! printf '%s\\n' "${PYINSTALLER_ARGS[@]}" | grep -q -- '--add-binary'; then
  echo "No native pyogrio wheel libraries found in $PYOGRIO_LIBS_DIR" >&2
  exit 1
fi

uv run --with pyinstaller pyinstaller "${PYINSTALLER_ARGS[@]}" src/geomindlite/server/sidecar.py

# Fail early with a clear message instead of letting linuxdeploy report a
# missing hashed GDAL dependency several minutes into the AppImage build.
if ! find dist/sidecar/geomindlite-sidecar -type f -name 'libgdal*.so*' -print -quit | grep -q .; then
  echo "PyInstaller output is missing pyogrio's bundled libgdal shared library" >&2
  exit 1
fi
