"""Cache fills must not hold a Postgres transaction open across Redis I/O."""

from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from services.redis.cache.redis_user_cache import UserCache


def _loaded_row() -> tuple[MagicMock, MagicMock]:
    result = MagicMock()
    row = MagicMock()
    result.scalar_one_or_none.return_value = row
    session = MagicMock()
    session.execute = AsyncMock(return_value=result)
    return session, row


@pytest.mark.asyncio
async def test_user_cache_closes_session_before_redis_write() -> None:
    """Redis connect timeouts must not sit inside an open user transaction."""
    order: list[str] = []
    session, row = _loaded_row()

    @asynccontextmanager
    async def _session(_user_id: int):
        order.append("enter")
        try:
            yield session
        finally:
            order.append("exit")

    cache = UserCache()

    async def _cache_user(_user: object) -> bool:
        order.append("cache")
        return True

    with (
        patch("services.redis.cache.redis_user_cache.is_redis_available", return_value=False),
        patch("services.redis.cache.redis_cache_stampede.is_redis_available", return_value=False),
        patch("services.redis.cache.redis_user_cache.user_rls_session", _session),
        patch.object(cache, "cache_user_if_absent", new=AsyncMock(side_effect=_cache_user)),
    ):
        loaded = await cache.get_by_id(7)

    assert loaded is row
    assert order == ["enter", "exit", "cache"]
