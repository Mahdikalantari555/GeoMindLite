"""Gateway-core integration: envelope, health, workspace routes, auth, CORS."""

from __future__ import annotations

import pytest

pytestmark = pytest.mark.asyncio


async def test_health_reports_automatically_initialized_default_project(app, client):
    resp = await client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is True
    assert body["project"]["configured"] is True
    assert body["project"]["name"] == "Default Project"
    assert body["project"]["is_default"] is True
    assert body["workspace"]["configured"] is True


async def test_create_and_status(client, tmp_path):
    resp = await client.post(
        "/api/v1/workspace", json={"path": str(tmp_path / "ws")}
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["configured"] is True
    assert body["db"]["schema_version"] >= 1

    status = await client.get("/api/v1/workspace")
    assert status.status_code == 200
    assert status.json()["configured"] is True


async def test_optional_project_switch_preserves_previous_project(client, tmp_path):
    first_path = tmp_path / "ws"
    second_path = tmp_path / "other"
    first = await client.post("/api/v1/workspace", json={"path": str(first_path)})
    assert first.status_code == 200

    second = await client.post(
        "/api/v1/workspace", json={"path": str(second_path)}
    )
    assert second.status_code == 200
    assert (first_path / "geomindlite.sqlite3").is_file()
    health = (await client.get("/health")).json()
    assert health["project"]["name"] == "other"
    assert health["project"]["is_default"] is False


async def test_create_refuses_existing_dir_without_overwrite(client, tmp_path):
    from geomindlite.workspace import create_workspace

    create_workspace(tmp_path / "existing")
    resp = await client.post(
        "/api/v1/workspace", json={"path": str(tmp_path / "existing")}
    )
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "workspace_exists"

    ok = await client.post(
        "/api/v1/workspace",
        json={"path": str(tmp_path / "existing"), "overwrite_ok": True},
    )
    assert ok.status_code == 200


async def test_validation_error_redacts_input(client):
    # unknown field (extra=forbid) → 422, value never echoed
    resp = await client.post("/api/v1/workspace", json={"bogus": "sekret"})
    assert resp.status_code == 422
    assert "sekret" not in resp.text
    assert resp.json()["error"]["code"] == "validation_error"

    # missing required field → 422
    resp = await client.post("/api/v1/workspace", json={})
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "validation_error"


async def test_unknown_route_envelope(client):
    resp = await client.get("/api/v1/nope")
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "not_found"


async def test_settings_secret_flow(client, tmp_path, monkeypatch):
    monkeypatch.delenv("GEOMINDLITE_TEST_KEY", raising=False)
    await client.post("/api/v1/workspace", json={"path": str(tmp_path / "ws")})

    resp = await client.put(
        "/api/v1/workspace/settings",
        json={
            "llm_api_key": "sk-runtime",
            "llm_api_key_env": "GEOMINDLITE_TEST_KEY",
            "llm_model_id": "free-model",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["settings"]["llm_api_key_env"] == "GEOMINDLITE_TEST_KEY"
    assert "sk-runtime" not in resp.text
    import os

    assert os.environ["GEOMINDLITE_TEST_KEY"] == "sk-runtime"

    # invalid env name → invalid_key_env, nothing changed
    bad = await client.put(
        "/api/v1/workspace/settings",
        json={"llm_api_key_env": "PATH"},
    )
    assert bad.status_code == 400
    assert bad.json()["error"]["code"] == "invalid_key_env"

    # unknown field → 422, secret-free
    unknown = await client.put(
        "/api/v1/workspace/settings", json={"nope": "x"}
    )
    assert unknown.status_code == 422


async def test_token_enforcement(monkeypatch, tmp_path):
    monkeypatch.setenv("GEOMINDLITE_PROJECT", str(tmp_path / "project"))
    monkeypatch.setenv("GEOMINDLITE_API_TOKEN", "t0ps3cret")
    from geomindlite.server.app import create_app

    app = create_app()
    import httpx

    async with app.router.lifespan_context(app):
        client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1"
        )
        # health exempt
        health = await client.get("/health")
        assert health.status_code == 200
        # API requires token
        denied = await client.get("/api/v1/workspace")
        assert denied.status_code == 401
        assert denied.json()["error"]["code"] == "unauthorized"
        allowed = await client.get(
            "/api/v1/workspace", headers={"Authorization": "Bearer t0ps3cret"}
        )
        assert allowed.status_code == 200
        await client.aclose()


async def test_cors_origins(monkeypatch, tmp_path):
    monkeypatch.setenv("GEOMINDLITE_PROJECT", str(tmp_path / "project"))
    monkeypatch.setenv("GEOMINDLITE_CORS_ORIGINS", "http://good.example")
    from geomindlite.server.app import create_app

    app = create_app()
    import httpx

    async with app.router.lifespan_context(app):
        client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1"
        )
        good = await client.get(
            "/health", headers={"Origin": "http://good.example"}
        )
        assert good.headers.get("access-control-allow-origin") == "http://good.example"
        evil = await client.get("/health", headers={"Origin": "http://evil.example"})
        assert "access-control-allow-origin" not in evil.headers
        await client.aclose()


async def test_request_id_echo(client):
    resp = await client.get("/health", headers={"x-request-id": "abc123"})
    assert resp.headers["x-request-id"] == "abc123"
