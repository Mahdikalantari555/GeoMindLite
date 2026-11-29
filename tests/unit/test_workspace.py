"""Workspace lifecycle: create, refuse-ambiguous, reopen, status."""

from __future__ import annotations

from pathlib import Path

import pytest

from geomindlite.errors import WorkspaceExistsError, WorkspaceNotConfiguredError
from geomindlite.workspace import (
    create_workspace,
    db_path_for,
    open_workspace,
    workspace_state,
)


def test_create_and_status(tmp_path: Path) -> None:
    ws = create_workspace(tmp_path / "ws")
    assert db_path_for(ws.root).is_file()
    assert (ws.root / "objects").is_dir()
    assert (ws.root / "workspace.yaml").is_file()
    status = ws.status()
    assert status["configured"] is True
    assert status["db"]["schema_version"] >= 1


def test_create_refuses_existing_without_overwrite(tmp_path: Path) -> None:
    root = tmp_path / "ws"
    create_workspace(root)
    with pytest.raises(WorkspaceExistsError):
        create_workspace(root)
    # overwrite_ok replaces cleanly
    ws = create_workspace(root, overwrite_ok=True)
    assert ws.db.status()["schema_version"] >= 1


def test_open_missing_is_not_configured(tmp_path: Path) -> None:
    with pytest.raises(WorkspaceNotConfiguredError):
        open_workspace(tmp_path / "nope")
    assert workspace_state(tmp_path / "nope") == {"configured": False}


def test_reopen_preserves_settings_and_objects(tmp_path: Path) -> None:
    root = tmp_path / "ws"
    ws = create_workspace(root)
    digest = ws.objects.put_bytes(b"persist me")
    ws.settings.llm_model_id = "test-model"
    ws.persist_settings()

    reopened = open_workspace(root)
    assert reopened.settings.llm_model_id == "test-model"
    assert reopened.objects.read_bytes(digest) == b"persist me"


def test_object_write_through_workspace(tmp_path: Path) -> None:
    ws = create_workspace(tmp_path / "ws")
    digest = ws.objects.put_bytes(b"payload")
    assert ws.objects.verify(digest)
    # object identity is the sha256 of content — provenance root
    import hashlib

    assert digest == hashlib.sha256(b"payload").hexdigest()
