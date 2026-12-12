"""Shared fixtures: fresh app per test, lifespan managed, env scrubbed."""

from __future__ import annotations

import httpx
import pytest
import pytest_asyncio

from geomindlite.server.app import create_app


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.delenv("GEOMINDLITE_API_TOKEN", raising=False)
    monkeypatch.delenv("GEOMINDLITE_WORKSPACE", raising=False)
    monkeypatch.setenv("GEOMINDLITE_PROJECT", str(tmp_path / "default-project"))
    return create_app()


@pytest_asyncio.fixture
async def client(app):
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://127.0.0.1"
        ) as c:
            yield c
