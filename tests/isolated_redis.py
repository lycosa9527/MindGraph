"""Run a disposable Redis process per test, without opening a TCP port."""

import asyncio
import shutil
import tempfile
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from redis.asyncio import Redis
from redis.exceptions import ConnectionError as RedisConnectionError


@asynccontextmanager
async def isolated_redis(*, redisjson: bool = False) -> AsyncIterator[Redis]:
    """Use a private Unix socket; never use the developer's Redis URL."""
    server = shutil.which("redis-server")
    if not server:
        pytest.skip("Requires a local redis-server binary")
    modules: list[str] = []
    if redisjson:
        module = Path("/usr/lib/redis/modules/rejson.so")
        if not module.is_file():
            pytest.skip("Requires RedisJSON")
        modules = ["--loadmodule", str(module)]
    with tempfile.TemporaryDirectory() as directory:
        socket = f"{directory}/redis.sock"
        process = await asyncio.create_subprocess_exec(
            server,
            "--port",
            "0",
            "--unixsocket",
            socket,
            "--save",
            "",
            "--appendonly",
            "no",
            *modules,
            cwd=directory,
            stdout=asyncio.subprocess.DEVNULL,
        )
        try:
            async with Redis(unix_socket_path=socket, decode_responses=True) as client:
                async with asyncio.timeout(5):
                    while True:
                        try:
                            await client.ping()
                            break
                        except RedisConnectionError:
                            if process.returncode is not None:
                                pytest.fail("Disposable Redis stopped during startup")
                            await asyncio.sleep(0.02)
                yield client
        finally:
            if process.returncode is None:
                process.terminate()
            await process.wait()
