"""Worker module owned by the emergency service. Consumer and timer arrive in P4-03.

May import only ``emergency.domain``, ``emergency.adapters``, ``citypulse_common`` and
``worker.runtime`` (import-linter contract 5).
"""

from citypulse_common.settings import BaseServiceSettings
from worker.runtime import Registry


def register(registry: Registry, settings: BaseServiceSettings) -> None:
    """Add this module's consumers and timers to ``registry``. None yet."""


__all__ = ["register"]
