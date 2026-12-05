"""``GET /healthz`` for the Identity service (mounted at the root, not under ``/api``)."""

from __future__ import annotations

from citypulse_common.health import make_health_router
from identity import SERVICE_NAME, __version__

router = make_health_router(SERVICE_NAME, __version__)
