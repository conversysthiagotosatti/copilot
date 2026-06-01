import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


@pytest.mark.asyncio
async def test_health():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


@pytest.mark.asyncio
async def test_ingest_agent():
    transport = ASGITransport(app=app)
    headers = {"X-Tenant-ID": "1", "X-Trace-ID": "test-agent-trace"}
    body = {
        "tenant_id": "1",
        "trace_id": "test-agent-trace",
        "agent": "credit_agent",
        "action": "awaiting_confirmation",
        "latency_ms": 42.5,
        "success": True,
        "service": "copilot-marketplace",
        "session_id": "sess-1",
        "amount": 5000,
        "cliente_id": 1,
    }
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.post("/api/v1/telemetry/agents", json=body, headers=headers)
    assert r.status_code == 200
    data = r.json()
    assert data.get("accepted") is True
    assert data.get("agent") == "credit_agent"
