from __future__ import annotations

import pytest

from geomindlite.errors import GeoLiteError
from geomindlite.skills import save_skill, validate_definition
from geomindlite.workspace import create_workspace


def seed_layer(workspace):
    workspace.db.write(lambda conn: conn.execute(
        "INSERT INTO layer (id,name,kind,source_path,band,digest) "
        "VALUES ('layer-a','Red','raster','missing.tif','red','digest')"
    ))


def test_skill_is_restricted_and_versioned(tmp_path):
    workspace = create_workspace(tmp_path / "workspace")
    seed_layer(workspace)
    definition = {
        "name": "Field summary", "description": "Summarize one layer",
        "steps": [{"action": "statistics", "params": {"layer_ids": ["layer-a"]}}],
    }
    validated = validate_definition(definition, workspace)
    first = save_skill(workspace, validated.model_dump())
    second = save_skill(workspace, validated.model_dump())
    assert (first["version"], second["version"]) == (1, 2)


def test_skill_rejects_code_unknown_layers_and_ambiguous_target(tmp_path):
    workspace = create_workspace(tmp_path / "workspace")
    seed_layer(workspace)
    unsafe = {
        "name": "Unsafe", "description": "No",
        "steps": [{"action": "python", "params": {"code": "import os"}}],
    }
    with pytest.raises(GeoLiteError, match="schema_version"):
        validate_definition(unsafe, workspace)
    missing = {
        "name": "Missing", "description": "No",
        "steps": [{"action": "statistics", "params": {"layer_ids": ["missing"]}}],
    }
    with pytest.raises(GeoLiteError, match="missing layers"):
        validate_definition(missing, workspace)
    ambiguous = {
        "name": "Ambiguous", "description": "No",
        "steps": [{"action": "time_series", "params": {"layer_ids": ["layer-a"]}}],
    }
    with pytest.raises(GeoLiteError, match="exactly one"):
        validate_definition(ambiguous, workspace)
