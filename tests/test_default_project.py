from __future__ import annotations

import pytest

from geomindlite.server import state as state_module
from geomindlite.server.state import AppState
from geomindlite.workspace import create_workspace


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
async def test_legacy_workspace_environment_opens_existing_data(
    tmp_path, monkeypatch
):
    root = tmp_path / "existing-project"
    existing = create_workspace(root)
    existing.db.write(
        lambda conn: conn.execute(
            "INSERT INTO conversation (id, title) VALUES (?, ?)",
            ("legacy-project-canary", "Preserve existing data"),
        )
    )
    existing.db.close()
    monkeypatch.delenv(state_module.PROJECT_ENV, raising=False)
    monkeypatch.setenv(state_module.LEGACY_WORKSPACE_ENV, str(root))

    state = AppState()
    await state.startup()
    try:
        assert state.workspace is not None
        assert state.workspace.root == root
        assert state.is_default_project is False
        assert state.project_name == "existing-project"
        row = state.workspace.db.read(
            lambda conn: conn.execute(
                "SELECT title FROM conversation WHERE id=?",
                ("legacy-project-canary",),
            ).fetchone()
        )
        assert row["title"] == "Preserve existing data"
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


@pytest.mark.asyncio
async def test_creating_an_optional_project_preserves_default_project(
    client, app, tmp_path
):
    default_root = app.state.core.workspace.root
    response = await client.post(
        "/api/v1/workspace",
        json={"path": str(tmp_path / "named-project")},
    )

    assert response.status_code == 200
    assert app.state.core.workspace is not None
    assert app.state.core.workspace.root == tmp_path / "named-project"
    assert (default_root / state_module.DB_FILENAME).is_file()
    health = (await client.get("/api/health")).json()
    assert health["project"]["name"] == "named-project"
    assert health["project"]["is_default"] is False


@pytest.mark.asyncio
async def test_active_project_cannot_be_overwritten_during_switch(client, app):
    active_root = app.state.core.workspace.root
    response = await client.post(
        "/api/v1/workspace",
        json={"path": str(active_root), "overwrite_ok": True},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "project_already_active"
    assert (active_root / state_module.DB_FILENAME).is_file()
