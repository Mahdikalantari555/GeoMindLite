from __future__ import annotations

import pytest

from geomindlite.server import state as state_module
from geomindlite.server.state import AppState


@pytest.mark.asyncio
async def test_startup_creates_default_project_without_manual_setup(
    tmp_path, monkeypatch
):
    root = tmp_path / "default-project"
    monkeypatch.delenv(state_module.PROJECT_ENV, raising=False)
    monkeypatch.delenv(state_module.LEGACY_WORKSPACE_ENV, raising=False)
    monkeypatch.setattr(state_module, "DEFAULT_PROJECT_DIR", root)

    state = AppState()
    await state.startup()
    try:
        assert state.workspace is not None
        assert state.workspace.root == root
        assert state.workspace.db_path.is_file()
        assert state.is_default_project is True
        assert state.project_name == "Default Project"
    finally:
        await state.shutdown()


@pytest.mark.asyncio
async def test_legacy_workspace_environment_remains_supported(
    tmp_path, monkeypatch
):
    root = tmp_path / "existing-project"
    monkeypatch.delenv(state_module.PROJECT_ENV, raising=False)
    monkeypatch.setenv(state_module.LEGACY_WORKSPACE_ENV, str(root))

    state = AppState()
    await state.startup()
    try:
        assert state.workspace is not None
        assert state.workspace.root == root
        assert state.is_default_project is False
        assert state.project_name == "existing-project"
    finally:
        await state.shutdown()


@pytest.mark.asyncio
async def test_new_project_environment_takes_precedence_over_legacy(
    tmp_path, monkeypatch
):
    new_root = tmp_path / "new-project"
    old_root = tmp_path / "legacy-project"
    monkeypatch.setenv(state_module.PROJECT_ENV, str(new_root))
    monkeypatch.setenv(state_module.LEGACY_WORKSPACE_ENV, str(old_root))

    state = AppState()
    await state.startup()
    try:
        assert state.workspace is not None
        assert state.workspace.root == new_root
        assert not (old_root / state_module.DB_FILENAME).exists()
    finally:
        await state.shutdown()
