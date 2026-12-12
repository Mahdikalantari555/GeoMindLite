import pytest

pytestmark = pytest.mark.asyncio


async def test_dns_rebinding_host_is_rejected(client):
    response = await client.get("/api/health", headers={"host": "attacker.example"})
    assert response.status_code == 400
