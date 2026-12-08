"""Redis connection that resolves its host name in the thread executor (P3-06 R3).

Why: uvicorn runs on uvloop. When redis-py's connect timeout (2 s) cancels
``loop.create_connection("redis", 6379)`` while DNS is still failing (a stopped compose
container takes more than 2 s to answer), uvloop leaves its internal DNS future to fail later
with ``gaierror``, unread: asyncio logs "Future exception was never retrieved" (P3-03 §6, AC2).

Fix: resolve first with ``socket.getaddrinfo`` in the default executor (asyncio's
``wrap_future`` drops a late result of a cancelled lookup silently), bounded by the same connect
timeout, then let redis-py connect to the IP address. Everything else (socket options, retries,
error mapping to ``ConnectionError``/``TimeoutError``) stays redis-py's own code.
"""

from __future__ import annotations

import asyncio
import socket
from collections.abc import Mapping
from typing import Any

from redis.asyncio.connection import Connection


class ExecutorResolvedConnection(Connection):
    """:class:`redis.asyncio.connection.Connection` with cancel-safe host resolution."""

    _resolved_host: str | None = None

    async def _connect(self) -> None:
        self._resolved_host = await self._resolve()
        try:
            await super()._connect()
        finally:
            self._resolved_host = None

    def _connection_arguments(self) -> Mapping[str, Any]:
        arguments = dict(super()._connection_arguments())
        if self._resolved_host is not None:
            arguments["host"] = self._resolved_host
        return arguments

    async def _resolve(self) -> str:
        loop = asyncio.get_running_loop()
        async with asyncio.timeout(self.socket_connect_timeout):
            infos = await loop.run_in_executor(
                None, socket.getaddrinfo, self.host, self.port, 0, socket.SOCK_STREAM
            )
        if not infos:
            raise OSError(f"getaddrinfo returned no address for {self.host!r}")
        return str(infos[0][4][0])
