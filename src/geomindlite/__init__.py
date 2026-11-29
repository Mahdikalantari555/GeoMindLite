"""GeoMindLite — data-sovereign remote-sensing agent (lean rebuild of GeoMind).

One package: storage, ingest, retrieval, qa, agent, scenes, server.
See AGENTS.md for invariants and openspec/ for the specs of record.
"""

from __future__ import annotations

__version__ = "0.1.0"

from geomindlite.errors import GeoLiteError

__all__ = ["GeoLiteError", "__version__"]
