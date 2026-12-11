#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

# manylinux wheels ship native dependencies in sibling *.libs directories.
# Discover every such directory instead of maintaining a fragile package allowlist:
# geospatial, scientific, and image wheels routinely add new hashed libraries.
WHEEL_LIBS_DIRS="$(uv run python - <<'PY'
from pathlib import Path
import site

seen = set()
for root in site.getsitepackages():
    for path in Path(root).glob("*.libs"):
        if path.is_dir() and path not in seen:
            seen.add(path)
            print(path)
PY
)"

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
  local destination
  local count=0
  destination="$(basename "$libs_dir")"

  while IFS= read -r -d '' library; do
    PYINSTALLER_ARGS+=(--add-binary "$library:$destination")
    ((count += 1))
  done < <(find "$libs_dir" -maxdepth 1 \( -type f -o -type l \) \( -name '*.so' -o -name '*.so.*' \) -print0 | sort -z)

  if [[ "$count" -gt 0 ]]; then
    echo "Bundling $count native libraries from $libs_dir into $destination"
  fi
}

while IFS= read -r libs_dir; do
  [[ -n "$libs_dir" ]] && add_wheel_native_libs "$libs_dir"
done <<< "$WHEEL_LIBS_DIRS"

uv run --with pyinstaller pyinstaller "${PYINSTALLER_ARGS[@]}" src/geomindlite/server/sidecar.py

# Fail early with actionable errors instead of letting linuxdeploy discover
# missing hashed wheel dependencies late in the AppImage bundling phase.
SIDECAR_DIR="dist/sidecar/geomindlite-sidecar"
for required_library in libgdal libscipy_openblas64_ libcrc32c libgeos_c libavif; do
  if ! find "$SIDECAR_DIR" -type f -name "${required_library}*.so*" -print -quit | grep -q .; then
    echo "PyInstaller output is missing wheel native library: ${required_library}" >&2
    exit 1
  fi
done
