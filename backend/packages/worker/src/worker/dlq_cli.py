"""Inspect and replay dead letters (D6-7)::

    python -m worker.dlq_cli list civic.intake
    python -m worker.dlq_cli replay civic.intake [--id 1765000000000-0]

``list`` prints metadata only, never the payload (it may hold personal data). ``replay`` moves
entries back to the main stream, as new entries with a fresh delivery count.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections.abc import Sequence

from redis.asyncio import Redis

from citypulse_common.settings import BaseServiceSettings
from citypulse_common.streams import GROUPS
from worker.runtime.dlq import list_dead, replay
from worker.runtime.pools import create_redis


async def run_list(redis: Redis, stream: str) -> int:
    dead = await list_dead(redis, stream)
    for d in dead:
        print(
            f"{d.id}  type={d.type}  error={d.error}  deliveries={d.deliveries}  "
            f"failed_at={d.failed_at}  source_id={d.source_id}"
        )
    print(f"{len(dead)} dead letter(s) in {stream}.dlq")
    return 0


async def run_replay(redis: Redis, stream: str, entry_id: str | None) -> int:
    ids = [entry_id] if entry_id else [d.id for d in await list_dead(redis, stream)]
    missing = 0
    for old_id in ids:
        new_id = await replay(redis, stream, old_id)
        if new_id is None:
            missing += 1
            print(f"{old_id}  not found", file=sys.stderr)
        else:
            print(f"{old_id} -> {new_id}")
    print(f"{len(ids) - missing} replayed to {stream}")
    return 1 if missing else 0


async def _run(args: argparse.Namespace) -> int:
    redis = create_redis(BaseServiceSettings(service_name="worker"))
    try:
        if args.command == "list":
            return await run_list(redis, args.stream)
        return await run_replay(redis, args.stream, args.id)
    finally:
        await redis.aclose()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m worker.dlq_cli")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("list", "replay"):
        command = commands.add_parser(name)
        command.add_argument("stream", choices=sorted(GROUPS), help="main stream name")
        if name == "replay":
            command.add_argument("--id", help="one dead-letter id (default: all)")
    return asyncio.run(_run(parser.parse_args(argv)))


if __name__ == "__main__":
    sys.exit(main())
