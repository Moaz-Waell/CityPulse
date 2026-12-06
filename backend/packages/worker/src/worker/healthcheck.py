"""Worker health check: ``python -m worker.healthcheck`` exits 0 only if Redis answers ``PING``."""

from __future__ import annotations

import sys

from redis import Redis
from redis.backoff import NoBackoff
from redis.exceptions import RedisError
from redis.retry import Retry

from citypulse_common.settings import BaseServiceSettings

_TIMEOUT_S = 2.0  # compose kills the check after 5 s


def main() -> int:
    client = Redis.from_url(
        BaseServiceSettings(service_name="worker").redis_url(),
        socket_timeout=_TIMEOUT_S,
        socket_connect_timeout=_TIMEOUT_S,
        retry=Retry(NoBackoff(), 0),
    )
    try:
        return 0 if client.ping() else 1
    except RedisError as exc:
        print(f"redis not reachable: {type(exc).__name__}", file=sys.stderr)
        return 1
    finally:
        client.close()


if __name__ == "__main__":
    sys.exit(main())
