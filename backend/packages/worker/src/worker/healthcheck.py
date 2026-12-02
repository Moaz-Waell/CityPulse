"""Worker health check: ``python -m worker.healthcheck`` (compose healthcheck, exit code 0 = OK).

Phase 0: always healthy. Phase 1 will check the Redis connection and consumer-group liveness.
"""

from __future__ import annotations

import sys


def main() -> int:
    return 0


if __name__ == "__main__":
    sys.exit(main())
