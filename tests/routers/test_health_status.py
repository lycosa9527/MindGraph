"""Public liveness contract for monitors."""

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from routers.core.health import router


@pytest.mark.asyncio
async def test_public_status_is_liveness_only() -> None:
    """A probe without credentials gets no process or deployment metadata."""
    app = FastAPI()
    app.include_router(router)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="https://test.local") as client:
        response = await client.get("/status")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
