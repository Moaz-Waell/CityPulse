"""Worker module owned by the civic service. Consumers and timers arrive in P3-02 and P5-02.

May import only ``civic.domain``, ``civic.adapters``, ``citypulse_common`` and
``worker.runtime`` (import-linter contract 5).
"""

from citypulse_common.settings import BaseServiceSettings
from worker.runtime import Registry


def register(registry: Registry, settings: BaseServiceSettings) -> None:
    """Add this module's consumers and timers to ``registry``. None yet."""


__all__ = ["register"]
