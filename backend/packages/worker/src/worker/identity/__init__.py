"""Worker module owned by the identity service: the ``notify.outbound`` consumer (P2-03); the
``kyc.verify`` consumer arrives in P2-02.

May import only ``identity.domain``, ``identity.adapters``, ``citypulse_common`` and
``worker.runtime`` (import-linter contract 5).
"""

from citypulse_common.settings import BaseServiceSettings
from worker.identity.notify import build_notify_consumer
from worker.runtime import Registry


def register(registry: Registry, settings: BaseServiceSettings) -> None:
    """Add this module's consumers and timers to ``registry``."""
    registry.add_consumer(build_notify_consumer(registry, settings))


__all__ = ["register"]
