"""Worker module owned by the identity service. Consumers arrive in P2-02 and P2-03.

May import only ``identity.domain``, ``identity.adapters``, ``citypulse_common`` and
``worker.runtime`` (import-linter contract 5).
"""

from citypulse_common.settings import BaseServiceSettings
from worker.runtime import Registry


def register(registry: Registry, settings: BaseServiceSettings) -> None:
    """Add this module's consumers and timers to ``registry``. None yet."""


__all__ = ["register"]
