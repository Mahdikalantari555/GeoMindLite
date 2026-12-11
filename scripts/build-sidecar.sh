#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

# Some manylinux wheels keep hashed native dependencies in sibling *.libs
# directories. PyInstaller's --collect-all does not reliably include those
# wheel-level directories, while linuxdeploy resolves DT_NEEDED entries from
# the frozen extensions' RUNPATH.
PYOGRIO_LIBS_DIR="$(uv run python -c 'from pathlib import Path; import pyogrio; print(Path(pyogrio.__file__).resolve().parent.parent / "pyogrio.libs")')"
NUMPY_LIBS_DIR="$(uv run python -c 'from pathlib import Path; import numpy; print(Path(numpy.__file__).resolve().parent.parent / "numpy.libs")')"
RASTERIO_LIBS_DIR="$(uv run python -c 'from pathlib import Path; import rasterio; print(Path(rasterio.__file__).resolve().parent.parent / "rasterio.libs")')"
GOOGLE_CRC32C_LIBS_DIR="$(uv run python -c 'from pathlib import Path; import google_crc32c; print(Path(google_crc32c.__file__).resolve().parent.parent / "google_crc32c.libs")')"
SHAPELY_LIBS_DIR="$(uv run python -c 'from pathlib import Path; import shapely; print(Path(shapely.__file__).resolve().parent.parent / "shapely.libs")')"
SCIPY_LIBS_DIR="$(uv run python -c 'from pathlib import Path; import scipy; print(Path(scipy.__file__).resolve().parent.parent / "scipy.libs")')"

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
  --collect-all numpy
  --collect-all sqlite_vec
  --collect-all rioxarray
  --collect-all xarray
  --collect-all zarr
  --distpath dist/sidecar
  --workpath .pyinstaller-build
)

add_wheel_native_libs() {
  local libs_dir="$1"
  local destination="$2"
  local count=0

  if [[ ! -d "$libs_dir" ]]; then
    echo "Expected wheel native-library directory at $libs_dir" >&2
    return 1
  fi

  while IFS= read -r -d '' library; do
    PYINSTALLER_ARGS+=(--add-binary "$library:$destination")
    ((count += 1))
  done < <(find "$libs_dir" -maxdepth 1 -type f \( -name '*.so' -o -name '*.so.*' \) -print0 | sort -z)

  if [[ "$count" -eq 0 ]]; then
    echo "No native shared libraries found in $libs_dir" >&2
    return 1
  fi
  echo "Bundling $count native libraries from $libs_dir into $destination"
}

add_wheel_native_libs "$PYOGRIO_LIBS_DIR" "pyogrio.libs"
add_wheel_native_libs "$RASTERIO_LIBS_DIR" "rasterio.libs"
add_wheel_native_libs "$GOOGLE_CRC32C_LIBS_DIR" "google_crc32c.libs"
add_wheel_native_libs "$SHAPELY_LIBS_DIR" "shapely.libs"
add_wheel_native_libs "$NUMPY_LIBS_DIR" "numpy.libs"
if [[ -d "$SCIPY_LIBS_DIR" ]]; then
  add_wheel_native_libs "$SCIPY_LIBS_DIR" "scipy.libs"
fi

uv run --with pyinstaller pyinstaller "${PYINSTALLER_ARGS[@]}" src/geomindlite/server/sidecar.py

# Fail early with actionable errors instead of letting linuxdeploy discover
# missing hashed wheel dependencies late in the AppImage bundling phase.
SIDECAR_DIR="dist/sidecar/geomindlite-sidecar"
for required_library in libgdal libscipy_openblas64_ libcrc32c libgeos_c; do
  if ! find "$SIDECAR_DIR" -type f -name "${required_library}*.so*" -print -quit | grep -q .; then
    echo "PyInstaller output is missing wheel native library: ${required_library}" >&2
    exit 1
  fi
done
